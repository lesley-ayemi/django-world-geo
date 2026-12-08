"""Django REST Framework fields for countries and subdivisions.

Install the extra first: ``pip install "django-world-geo[drf]"``.

    from world_geo.serializer_fields import CountryField, LocationSerializerMixin, SubdivisionField

    class CustomerSerializer(LocationSerializerMixin, serializers.ModelSerializer):
        country = CountryField()                # "NG" in and out
        state = SubdivisionField(required=False, allow_null=True)   # "NG-LA" in and out
        ships_to = CountryField(many=True)      # ["GH", "KE"], for a CountriesField

        class Meta:
            model = Customer
            fields = ["name", "country", "state", "ships_to"]

Input is case-insensitive, and an object with a ``code`` key is accepted too, so an API
client can send back exactly what it received. Retired codes and countries left out by
``WORLD_GEO_ONLY`` are rejected, the same as in the forms.
"""

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from . import conf
from .models import Country, Subdivision


def _code(field, data):
    """The code from ``"ng"`` or ``{"code": "ng", ...}``, upper-cased."""
    if isinstance(data, dict):
        data = data.get("code")
    if not isinstance(data, str):
        field.fail("incorrect_type", data_type=type(data).__name__)
    return data.strip().upper()


class CountryField(serializers.RelatedField):
    """A country as its alpha-2 code: ``"NG"``.

    ``country_dict=True`` returns ``{"code": "NG", "name": "Nigeria", "flag": "🇳🇬"}``
    instead, with the name in the active language. Works on a ``ForeignKey`` or
    ``CountryField`` (and on a ``CountriesField`` with ``many=True``).
    """

    default_error_messages = {
        "required": _("This field is required."),
        "does_not_exist": _("“{code}” is not a valid country code."),
        "incorrect_type": _("Expected a country code such as “NG”, but got {data_type}."),
    }

    def __init__(self, country_dict=False, **kwargs):
        self.country_dict = country_dict
        if not kwargs.get("read_only"):
            kwargs.setdefault("queryset", Country.objects.all())  # narrowed in get_queryset()
        super().__init__(**kwargs)

    def get_queryset(self):
        # Read per request, so WORLD_GEO_ONLY and retired countries always apply.
        return conf.countries()

    def use_pk_only_optimization(self):
        return not self.country_dict

    def to_internal_value(self, data):
        code = _code(self, data)
        try:
            return self.get_queryset().get(code=code)
        except Country.DoesNotExist:
            self.fail("does_not_exist", code=code)

    def to_representation(self, value):
        if not self.country_dict:
            return value.pk
        return {"code": value.code, "name": value.translated_name, "flag": value.flag}

    def display_value(self, instance):
        return instance.translated_name

    def get_choices(self, cutoff=None):
        # Key by code, so the browsable API's dropdown posts "NG" rather than a dict.
        queryset = self.get_queryset()
        if cutoff is not None:
            queryset = queryset[:cutoff]
        items = conf.by_translated_name(queryset, lambda c: c.translated_name, lambda c: c.code)
        return {c.code: self.display_value(c) for c in items}


class SubdivisionField(serializers.RelatedField):
    """A subdivision as its ISO 3166-2 code: ``"NG-LA"``.

    ``subdivision_dict=True`` returns ``{"code": "NG-LA", "name": "Lagos", "type": "State"}``
    instead. Input also accepts the numeric ``id`` the JSON endpoints return, so a
    frontend can post the value straight from the chained dropdown.
    """

    default_error_messages = {
        "required": _("This field is required."),
        "does_not_exist": _("“{code}” is not a valid subdivision code."),
        "incorrect_type": _("Expected a subdivision code such as “NG-LA”, but got {data_type}."),
    }

    def __init__(self, subdivision_dict=False, **kwargs):
        self.subdivision_dict = subdivision_dict
        if not kwargs.get("read_only"):
            kwargs.setdefault("queryset", Subdivision.objects.all())
        super().__init__(**kwargs)

    def get_queryset(self):
        return Subdivision.objects.current().filter(country__in=conf.countries()).select_related("country")

    def use_pk_only_optimization(self):
        return False  # the code isn't the primary key

    def to_internal_value(self, data):
        queryset = self.get_queryset()
        if isinstance(data, int) and not isinstance(data, bool):
            try:
                return queryset.get(pk=data)
            except Subdivision.DoesNotExist:
                self.fail("does_not_exist", code=data)
        code = _code(self, data)
        try:
            return queryset.get(code=code)
        except Subdivision.DoesNotExist:
            self.fail("does_not_exist", code=code)

    def to_representation(self, value):
        if not self.subdivision_dict:
            return value.code
        return {"code": value.code, "name": value.translated_name, "type": value.type}

    def display_value(self, instance):
        return f"{instance.translated_name} ({instance.country.translated_name})"

    def get_choices(self, cutoff=None):
        queryset = self.get_queryset()
        if cutoff is not None:
            queryset = queryset[:cutoff]
        return {s.code: self.display_value(s) for s in queryset}


class LocationSerializerMixin:
    """Reject a state that isn't in the chosen country, like ``ChainedLocationMixin`` does for forms.

    Rename the fields with ``world_geo_fields = {"country": "...", "state": "..."}``. On a
    partial update the missing half is taken from the instance, so sending only a new
    state is still checked against the saved country.
    """

    world_geo_fields = {"country": "country", "state": "state"}

    def validate(self, attrs):
        attrs = super().validate(attrs)
        country_name = self.world_geo_fields.get("country")
        state_name = self.world_geo_fields.get("state")
        instance = getattr(self, "instance", None)

        def current(name):
            if name in attrs:
                return attrs[name]
            return getattr(instance, name, None) if instance is not None else None

        country, state = current(country_name), current(state_name)
        if country is not None and state is not None and state.country_id != country.pk:
            raise serializers.ValidationError({state_name: [_("This is not in the selected country.")]})
        return attrs
