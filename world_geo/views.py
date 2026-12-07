"""JSON endpoints used by the chained dropdown widget (and usable by any frontend)."""

from django.http import Http404, JsonResponse
from django.views.decorators.http import require_GET

from . import conf
from .models import Continent

DETAIL_FIELDS = [
    "code", "alpha3", "numeric", "name", "iso_name", "official_name", "slug", "flag", "capital",
    "continent", "tld", "currency_code", "currency_name", "phone_code", "postal_code_format",
    "postal_code_regex", "population", "area_km2",
]


@require_GET
def countries(request):
    """``?continent=AF`` narrows the list to one continent."""
    qs = conf.countries()
    continent = request.GET.get("continent", "").upper()
    if continent:
        qs = qs.filter(continent=continent) if continent in Continent.values else qs.none()
    rows = qs.values_list("code", "name", "flag")
    return JsonResponse({"results": [{"id": c, "name": n, "flag": f} for c, n, f in rows]})


@require_GET
def country(request, code):
    obj = conf.countries().filter(code=code.upper()).prefetch_related("neighbours").first()
    if obj is None:
        raise Http404("No such country")
    data = {f: getattr(obj, f) for f in DETAIL_FIELDS}
    data["languages"] = obj.language_list
    data["neighbours"] = sorted(n.code for n in obj.neighbours.all() if not n.retired)
    data["subdivisions"] = conf.subdivisions(obj).count()
    return JsonResponse(data)


@require_GET
def states(request):
    """``?country=NG`` lists its top-level subdivisions; add ``&all=1`` for every level."""
    code = request.GET.get("country", "").upper()
    if len(code) != 2 or not conf.countries().filter(code=code).exists():
        return JsonResponse({"results": []})
    qs = conf.subdivisions(code, all_levels=request.GET.get("all") == "1")
    rows = qs.values_list("pk", "name", "code", "type")
    return JsonResponse({"results": [{"id": i, "name": n, "code": c, "type": t} for i, n, c, t in rows]})
