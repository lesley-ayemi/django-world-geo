"""Shortcut fields for pointing your models at Country.

``CountryField()`` is a ``ForeignKey`` to Country and ``CountriesField()`` is a
``ManyToManyField``. They only fill in sensible defaults: pass any ForeignKey or
ManyToManyField argument to override them.
"""

from django.db import models


class CountryField(models.ForeignKey):
    """A foreign key to ``world_geo.Country``. The column holds the alpha-2 code, e.g. "NG"."""

    def __init__(self, to="world_geo.Country", on_delete=models.PROTECT, **kwargs):
        kwargs.setdefault("related_name", "+")
        super().__init__(to, on_delete, **kwargs)


class CountriesField(models.ManyToManyField):
    """Several countries, stored in a join table you can filter, index and join on.

    Unlike django-countries' ``CountryField(multiple=True)``, which stores "NG,GH,KE" in one
    text column, ``Model.objects.filter(countries__code="GH")`` works and uses an index.
    """

    def __init__(self, to="world_geo.Country", **kwargs):
        kwargs.setdefault("related_name", "+")
        kwargs.setdefault("blank", True)
        super().__init__(to, **kwargs)
