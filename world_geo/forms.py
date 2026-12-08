import re

from django import forms
from django.core.exceptions import ValidationError

from . import conf
from .models import Country, Subdivision
from .widgets import ChainedSelect

CODE = re.compile(r"^[A-Za-z]{2}$")


def _name(obj):
    return obj.translated_name


class TranslatedChoiceIterator(forms.models.ModelChoiceIterator):
    """Options sorted by translated name, so French users see "Allemagne" under A.

    Countries listed in ``WORLD_GEO_FIRST`` stay at the top, in the order given.
    """

    def __iter__(self):
        if self.field.empty_label is not None:
            yield ("", self.field.empty_label)
        objs = list(self.queryset)
        is_country = bool(objs) and isinstance(objs[0], Country)
        code = (lambda o: o.pk) if is_country else None
        for obj in conf.by_translated_name(objs, self.field.label_from_instance, code):
            yield self.choice(obj)


def _translate(field):
    field.label_from_instance = _name
    field.iterator = TranslatedChoiceIterator
    field.widget.choices = field.choices


class ChainedLocationMixin:
    """Link a form's country -> state fields.

    * Narrows the state queryset to the chosen country, so a tampered POST is rejected.
    * Swaps in a ``ChainedSelect`` widget that refreshes in the browser without jQuery.
    * Applies ``WORLD_GEO_ONLY`` and ``WORLD_GEO_FIRST`` to the country list.
    * Works with ModelForms (e.g. models built on ``world_geo.models.Address``) and plain forms.

    Rename the fields with ``world_geo_fields = {"country": "...", "state": "..."}``. Set
    ``world_geo_all_levels = True`` to offer lower subdivision levels too, such as French
    departments as well as regions.
    """

    world_geo_fields = {"country": "country", "state": "state"}
    world_geo_all_levels = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        country_name = self._world_geo_name("country")
        state_name = self._world_geo_name("state")

        # Option labels are the bare name, matching what the JSON endpoints return.
        if country_name:
            field = self.fields[country_name]
            field.queryset = conf.countries()
            _translate(field)
        if state_name:
            code = self._world_geo_value(country_name) if country_name else None
            field = self.fields[state_name]
            field.queryset = (
                conf.subdivisions(code, self.world_geo_all_levels) if code else Subdivision.objects.none()
            )
            _translate(field)
            if country_name:
                old = field.widget
                field.widget = ChainedSelect(
                    "world_geo:states", "country", parent_id=self[country_name].auto_id or "",
                    empty_label=getattr(field, "empty_label", None) or "---------",
                    extra="all=1" if self.world_geo_all_levels else "", attrs=old.attrs,
                )
                field.widget.choices = field.choices

    def _world_geo_name(self, role):
        name = self.world_geo_fields.get(role)
        return name if name in self.fields else None

    def _world_geo_value(self, name):
        """The chosen country code: posted data first, then initial, then the instance."""
        if self.is_bound:
            value = self.data.get(self.add_prefix(name))
        else:
            value = self.initial.get(name)
            if value is None and getattr(self, "instance", None) is not None:
                value = getattr(self.instance, f"{name}_id", None)
        value = getattr(value, "pk", value)
        value = str(value or "")
        return value.upper() if CODE.match(value) else None

    def clean(self):
        cleaned = super().clean()
        country_name, state_name = self.world_geo_fields.get("country"), self.world_geo_fields.get("state")
        country, state = cleaned.get(country_name), cleaned.get(state_name)
        if country and state and state.country_id != country.pk:
            self.add_error(state_name, ValidationError("This is not in the selected country.", code="mismatch"))
        return cleaned


class LocationForm(ChainedLocationMixin, forms.Form):
    """Ready-made country -> state form."""

    country = forms.ModelChoiceField(queryset=conf.countries())
    state = forms.ModelChoiceField(queryset=Subdivision.objects.none(), required=False, label="State / province")
