from django.db import models
from django.utils.text import slugify
from django.utils.translation import pgettext


class Continent(models.TextChoices):
    AFRICA = "AF", "Africa"
    ANTARCTICA = "AN", "Antarctica"
    ASIA = "AS", "Asia"
    EUROPE = "EU", "Europe"
    NORTH_AMERICA = "NA", "North America"
    OCEANIA = "OC", "Oceania"
    SOUTH_AMERICA = "SA", "South America"


class GeoQuerySet(models.QuerySet):
    def current(self):
        """Leave out entries that have been removed from ISO 3166 since you first loaded them."""
        return self.filter(retired=False)


class Country(models.Model):
    """An ISO 3166-1 country, keyed by its two-letter code.

    The primary key is the alpha-2 code, so a foreign key to Country stores "NG" in the
    database, the same value django-countries' CountryField stores.
    """

    code = models.CharField(max_length=2, primary_key=True, help_text="ISO 3166-1 alpha-2")
    alpha3 = models.CharField(max_length=3, help_text="ISO 3166-1 alpha-3")
    numeric = models.CharField(max_length=3, help_text="ISO 3166-1 numeric")
    name = models.CharField(max_length=64, help_text="Short, commonly used name")
    iso_name = models.CharField(max_length=64, help_text="Name as written in ISO 3166-1")
    official_name = models.CharField(max_length=128, blank=True)
    slug = models.SlugField(max_length=64)
    flag = models.CharField(max_length=8, blank=True, help_text="Flag emoji")
    capital = models.CharField(max_length=64, blank=True)
    continent = models.CharField(max_length=2, choices=Continent.choices, blank=True)
    tld = models.CharField("TLD", max_length=8, blank=True, help_text="Country-code top-level domain, e.g. .ng")
    currency_code = models.CharField(max_length=3, blank=True, help_text="ISO 4217, e.g. NGN")
    currency_name = models.CharField(max_length=32, blank=True)
    phone_code = models.CharField(max_length=32, blank=True, help_text="International dialling code, e.g. +234")
    languages = models.CharField(max_length=128, blank=True, help_text="Comma-separated language tags")
    postal_code_format = models.CharField(max_length=64, blank=True, help_text="# is a digit, @ a letter")
    postal_code_regex = models.CharField(max_length=255, blank=True)
    population = models.BigIntegerField(null=True, blank=True)
    area_km2 = models.FloatField("area (km²)", null=True, blank=True)
    neighbours = models.ManyToManyField("self", blank=True, help_text="Countries sharing a land border")
    retired = models.BooleanField(default=False, help_text="No longer in ISO 3166-1")

    objects = GeoQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "countries"
        # Unique among current countries only, so ISO can reuse a code or name of a
        # retired country without the old row (which your records may point at) changing.
        constraints = [
            models.UniqueConstraint(fields=[f], condition=models.Q(retired=False), name=f"world_geo_unique_country_{f}")
            for f in ("alpha3", "numeric", "name", "slug")
        ]

    def __str__(self):
        return self.translated_name

    @property
    def translated_name(self):
        """``name`` in the active language, e.g. "Allemagne" for Germany in French.

        Falls back to the English ``name`` when there's no translation.
        """
        return pgettext("country", self.name)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    @classmethod
    def check(cls, **kwargs):
        # MySQL can't enforce the conditional unique constraints above, so Django skips them
        # and warns (models.W036) on every run of every project using this app. The loader
        # keeps those values unique on its own, so the warning isn't something the project
        # can act on: drop it here rather than make every MySQL user silence it.
        return [e for e in super().check(**kwargs) if e.id != "models.W036"]

    @property
    def language_list(self):
        """``["en-NG", "ha", "yo", "ig", "ff"]``"""
        return [lang for lang in self.languages.split(",") if lang]

    @property
    def phone_codes(self):
        """Every dialling code: ``["+1-809", "+1-829"]`` for the Dominican Republic."""
        return [p.strip() for p in self.phone_code.split(",") if p.strip()]

    def postal_code_is_valid(self, postal_code):
        """True if ``postal_code`` matches this country's format, or the country has none."""
        import re

        if not self.postal_code_regex:
            return True
        return re.fullmatch(self.postal_code_regex, postal_code.strip().upper()) is not None


class Subdivision(models.Model):
    """An ISO 3166-2 subdivision: a state, province, region, county and so on.

    Some countries have two levels, such as French regions and their departments.
    ``parent`` links the lower level to the upper one.
    """

    country = models.ForeignKey(Country, on_delete=models.CASCADE, related_name="subdivisions")
    code = models.CharField(max_length=10, unique=True, help_text="ISO 3166-2, e.g. NG-LA")
    name = models.CharField(max_length=96)
    type = models.CharField(max_length=64, blank=True, help_text="State, Province, Region, ...")
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="children"
    )
    retired = models.BooleanField(default=False, help_text="No longer in ISO 3166-2")

    objects = GeoQuerySet.as_manager()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.translated_name

    @property
    def translated_name(self):
        """``name`` in the active language where iso-codes has one, otherwise ``name``."""
        return pgettext("subdivision", self.name)


class Address(models.Model):
    """Abstract base: adds country and state foreign keys to your own model.

    Pair it with ``world_geo.forms.ChainedLocationMixin`` for linked dropdowns and
    server-side validation that the state belongs to the country.
    """

    country = models.ForeignKey(Country, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    state = models.ForeignKey(
        Subdivision, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
        verbose_name="state / province",
    )

    class Meta:
        abstract = True
