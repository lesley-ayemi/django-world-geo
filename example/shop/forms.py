from django import forms

from world_geo.forms import ChainedLocationMixin

from .models import Customer


class CustomerForm(ChainedLocationMixin, forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["name", "street", "country", "state"]
