from django import forms
from django.urls import reverse


class ChainedSelect(forms.Select):
    """A <select> that reloads its options from a JSON endpoint when its parent changes.

    ``ChainedLocationMixin`` wires these up for you; use the widget directly only for
    custom layouts. ``parent_id`` is the HTML id of the parent <select>, and ``extra``
    is a query string added to every request, e.g. ``"all=1"``.
    """

    def __init__(self, url_name, param, parent_id="", empty_label="---------", extra="", attrs=None):
        super().__init__(attrs)
        self.url_name, self.param, self.parent_id = url_name, param, parent_id
        self.empty_label, self.extra = empty_label, extra

    @property
    def media(self):
        return forms.Media(js=["world_geo/chained.js"])

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        url = reverse(self.url_name) + (f"?{self.extra}" if self.extra else "")
        context["widget"]["attrs"].update(
            {
                "data-world-geo-parent": self.parent_id,
                "data-world-geo-url": url,
                "data-world-geo-param": self.param,
                "data-world-geo-empty": self.empty_label,
            }
        )
        return context
