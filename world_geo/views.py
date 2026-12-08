"""JSON endpoints used by the chained dropdown widget (and usable by any frontend)."""

import hashlib
from functools import wraps

from django.http import Http404, JsonResponse
from django.conf import settings
from django.utils.cache import get_conditional_response, patch_cache_control, patch_vary_headers
from django.utils.translation import pgettext
from django.views.decorators.http import require_GET

from . import conf
from .models import Continent

DETAIL_FIELDS = [
    "code", "alpha3", "numeric", "name", "iso_name", "official_name", "slug", "flag", "capital",
    "continent", "tld", "currency_code", "currency_name", "phone_code", "postal_code_format",
    "postal_code_regex", "population", "area_km2",
]


def browser_cached(view):
    """Let browsers and CDNs reuse a successful response, then revalidate it cheaply.

    Adds ``Cache-Control: public, max-age=<WORLD_GEO_CACHE_SECONDS>`` and an ``ETag``
    built from the response body. Once the copy expires, the browser sends the ETag
    back and gets an empty ``304 Not Modified`` if nothing has changed. The data only
    changes when the loader runs or someone edits it in the admin, so a day is safe.
    """

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        response = view(request, *args, **kwargs)
        seconds = conf.cache_seconds()
        if seconds is None or response.status_code != 200:
            return response
        response["ETag"] = '"%s"' % hashlib.md5(response.content, usedforsecurity=False).hexdigest()
        patch_cache_control(response, public=True, max_age=seconds)
        if settings.USE_I18N:
            # Names are translated, so a shared cache must keep one copy per language.
            patch_vary_headers(response, ["Accept-Language"])
        return get_conditional_response(request, etag=response["ETag"], response=response)

    return wrapper


@require_GET
@browser_cached
def countries(request):
    """``?continent=AF`` narrows the list to one continent."""
    qs = conf.countries()
    continent = request.GET.get("continent", "").upper()
    if continent:
        qs = qs.filter(continent=continent) if continent in Continent.values else qs.none()
    rows = [{"id": c, "name": pgettext("country", n), "flag": f} for c, n, f in qs.values_list("code", "name", "flag")]
    rows = conf.by_translated_name(rows, lambda r: r["name"], lambda r: r["id"])
    return JsonResponse({"results": rows})


@require_GET
@browser_cached
def country(request, code):
    obj = conf.countries().filter(code=code.upper()).prefetch_related("neighbours").first()
    if obj is None:
        raise Http404("No such country")
    data = {f: getattr(obj, f) for f in DETAIL_FIELDS}
    data["translated_name"] = obj.translated_name
    data["languages"] = obj.language_list
    data["neighbours"] = sorted(n.code for n in obj.neighbours.all() if not n.retired)
    data["subdivisions"] = conf.subdivisions(obj).count()
    return JsonResponse(data)


@require_GET
@browser_cached
def states(request):
    """``?country=NG`` lists its top-level subdivisions; add ``&all=1`` for every level."""
    code = request.GET.get("country", "").upper()
    if len(code) != 2 or not conf.countries().filter(code=code).exists():
        return JsonResponse({"results": []})
    qs = conf.subdivisions(code, all_levels=request.GET.get("all") == "1")
    rows = [
        {"id": i, "name": pgettext("subdivision", n), "code": c, "type": t}
        for i, n, c, t in qs.values_list("pk", "name", "code", "type")
    ]
    return JsonResponse({"results": conf.by_translated_name(rows, lambda r: r["name"])})
