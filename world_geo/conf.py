"""Project settings, read on every call so tests can override them.

``WORLD_GEO_ONLY``: alpha-2 codes to offer in dropdowns and the JSON endpoints,
    e.g. ``["NG", "GH", "KE"]``. Leave unset to offer every country.
``WORLD_GEO_FIRST``: alpha-2 codes to list at the top of the country dropdown,
    in the order given, before the rest in alphabetical order.
``WORLD_GEO_CACHE_SECONDS``: how long browsers may reuse a JSON endpoint's response
    before checking it again. A day by default; ``0`` makes them check every time
    (still cheap, thanks to the ETag); ``None`` adds no caching headers at all.
"""

from django.conf import settings
from django.db.models import Case, IntegerField, Value, When


DEFAULT_CACHE_SECONDS = 60 * 60 * 24


def cache_seconds():
    return getattr(settings, "WORLD_GEO_CACHE_SECONDS", DEFAULT_CACHE_SECONDS)


def countries():
    """The countries to offer, with ``WORLD_GEO_ONLY`` and ``WORLD_GEO_FIRST`` applied."""
    from .models import Country

    qs = Country.objects.current()
    only = getattr(settings, "WORLD_GEO_ONLY", None)
    if only:
        qs = qs.filter(code__in=[c.upper() for c in only])
    first = [c.upper() for c in getattr(settings, "WORLD_GEO_FIRST", None) or []]
    if first:
        rank = Case(
            *[When(code=code, then=Value(i)) for i, code in enumerate(first)],
            default=Value(len(first)), output_field=IntegerField(),
        )
        qs = qs.annotate(_world_geo_rank=rank).order_by("_world_geo_rank", "name")
    return qs


def subdivisions(country, all_levels=False):
    """The current subdivisions of ``country`` (a Country or its code).

    Only the top level by default: US states, French regions, the four UK nations.
    Pass ``all_levels=True`` to include lower levels such as French departments.
    """
    from .models import Subdivision

    code = getattr(country, "pk", country)
    qs = Subdivision.objects.current().filter(country_id=code)
    return qs if all_levels else qs.filter(parent__isnull=True)
