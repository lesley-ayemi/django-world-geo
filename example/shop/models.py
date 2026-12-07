from django.db import models

from world_geo.fields import CountriesField
from world_geo.models import Address


class Customer(Address):
    name = models.CharField(max_length=100)
    street = models.CharField(max_length=200)
    ships_to = CountriesField()

    def __str__(self):
        return self.name
