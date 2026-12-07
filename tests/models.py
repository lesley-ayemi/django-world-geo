from django.db import models

from world_geo.fields import CountriesField, CountryField
from world_geo.models import Address


class Customer(Address):
    name = models.CharField(max_length=50)


class Supplier(models.Model):
    name = models.CharField(max_length=50)
    country = CountryField()
    billing_country = CountryField(null=True, blank=True)
    ships_to = CountriesField()
    sells_in = CountriesField()
