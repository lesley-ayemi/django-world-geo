# django-world-geo

[![Tests](https://github.com/lesley-ayemi/django-world-geo/actions/workflows/tests.yml/badge.svg)](https://github.com/lesley-ayemi/django-world-geo/actions/workflows/tests.yml)
[![PyPI](https://img.shields.io/pypi/v/django-world-geo)](https://pypi.org/project/django-world-geo/)

Every country and **ISO 3166-2 state, province and region** for Django, as real database models with dial codes, currencies and chained dropdowns that need no jQuery.

The sister package to [django-naija-geo](https://github.com/lesley-ayemi/django-naija-geo), which goes down to LGAs and wards for Nigeria.

## Why not django-countries?

[django-countries](https://github.com/SmileyChris/django-countries) is excellent at one thing: storing a two-letter code in a `CharField`. Address forms usually need more:

| | django-countries | django-world-geo |
|---|---|---|
| States / provinces | None: bring another package | 5,046 ISO 3166-2 subdivisions, chained to the country |
| Several countries per row | `multiple=True` stores `"NG,GH,KE"` in one text column | A real many-to-many: filter, join and index it |
| Country details | Names, codes, flag | Plus capital, continent, currency, dial code, TLD, languages, postal-code regex, population, area, neighbours |
| Database integrity | Any two letters are accepted | Foreign keys: the database rejects unknown codes |
| APIs | A DRF serializer field | DRF fields for country and state, plus ready-made `/countries/` and `/states/?country=NG` endpoints |
| Codes ISO withdraws | Vanish from the list | Kept and marked `retired`, so your records never break |
| Translated names | Countries | Countries in 84 languages, and states and provinces where iso-codes has them |

The country primary key is still the two-letter code, so a foreign key column holds `"NG"`, exactly what django-countries stores. That makes [switching over](#moving-from-django-countries) a schema change, not a data rewrite.

django-countries also translates country names, but not state or province names, because it has none.

## Install

```bash
pip install django-world-geo
```

```python
# settings.py
INSTALLED_APPS = [..., "world_geo"]

# urls.py
path("world-geo/", include("world_geo.urls")),
```

```bash
python manage.py migrate        # creates the tables and loads all the data (about a second)
```

After upgrading the package, run `migrate` again, or run `python manage.py load_world_geo` to refresh the data. Both are safe to re-run.

Works on SQLite, PostgreSQL and MySQL, all tested in CI. On MySQL:

- Use the `utf8mb4` character set (Django's default connection charset), or the flag emoji won't fit.
- Keep MySQL 8's default collation, `utf8mb4_0900_ai_ci`. The older `utf8mb4_unicode_ci` treats every emoji as equal, so filtering by `flag` would match every country. Filtering by `code` is fine either way.
- MySQL can't enforce the "unique among current countries" constraints, so they aren't created there. The loader keeps those values unique anyway, and the package doesn't raise Django's `models.W036` warning about it.

## Use it in a model

```python
from world_geo.fields import CountriesField, CountryField
from world_geo.models import Address

class Customer(Address):            # adds country and state foreign keys
    street = models.CharField(max_length=200)

class Supplier(models.Model):
    country = CountryField()        # a ForeignKey to Country, on_delete=PROTECT
    ships_to = CountriesField()     # a ManyToManyField to Country
```

```python
Supplier.objects.filter(ships_to="GH")
Supplier.objects.filter(ships_to__continent="AF").distinct()
supplier.country.phone_code         # "+234"
supplier.country.currency_code      # "NGN"
```

`CountryField` and `CountriesField` only set defaults (`related_name="+"`, `PROTECT`). Any `ForeignKey` or `ManyToManyField` argument still works, and so does a plain `ForeignKey("world_geo.Country", ...)`.

## Chained form

```python
from world_geo.forms import ChainedLocationMixin

class CustomerForm(ChainedLocationMixin, forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["street", "country", "state"]
```

```html
{{ form.media }}   {# loads world_geo/chained.js #}
{{ form }}
```

What the mixin does:

- Choosing a country reloads the state list.
- On the server it narrows the state queryset to the chosen country, so a tampered POST (Texas under Nigeria, say) fails validation.
- When editing an existing record, the state list is pre-filtered from the instance.
- Different field names: `world_geo_fields = {"country": "ship_country", "state": "ship_state"}`.
- The same form works in the Django admin, including inlines, and after HTMX swaps.
- There's a ready-made `world_geo.forms.LocationForm` for non-model forms.

### Which subdivisions appear

Some countries have two levels: French regions contain departments, and England contains counties. The dropdown shows the **top level** by default: US states, Nigerian states, German Länder, Italian regions, the four UK nations. For both levels, set `world_geo_all_levels = True` on the form. Each `Subdivision` has a `parent` and a `type` ("State", "Province", "Metropolitan department" and so on).

About 49 countries, mostly small territories such as Aruba, have no subdivisions, so `Address.state` is optional.

### Limit or reorder the countries

```python
# settings.py
WORLD_GEO_ONLY = ["NG", "GH", "KE", "ZA"]   # offer only these (forms and endpoints)
WORLD_GEO_FIRST = ["NG", "GH"]              # list these first, then the rest A–Z
```

## JSON endpoints

| URL | Returns |
|---|---|
| `/world-geo/countries/` | `{"results": [{"id": "NG", "name": "Nigeria", "flag": "🇳🇬"}, ...]}` |
| `/world-geo/countries/?continent=AF` | Countries in one continent (`AF AN AS EU NA OC SA`) |
| `/world-geo/countries/NG/` | Every detail: capital, currency, dial code, languages, neighbours and so on |
| `/world-geo/states/?country=NG` | `{"results": [{"id": 3, "name": "Lagos", "code": "NG-LA", "type": "State"}, ...]}` |
| `/world-geo/states/?country=FR&all=1` | Every level, not just the top |

Responses are cacheable, because the data only changes when you refresh it or edit it in the admin. Each one carries `Cache-Control: public, max-age=86400` and an `ETag`. Browsers and CDNs reuse a response for a day, then ask whether it has changed and get an empty `304 Not Modified` if it hasn't. So switching back and forth between countries in a form doesn't hit your server again.

```python
# settings.py
WORLD_GEO_CACHE_SECONDS = 3600   # an hour instead of a day
WORLD_GEO_CACHE_SECONDS = 0      # always revalidate (still cheap, thanks to the ETag)
WORLD_GEO_CACHE_SECONDS = None   # no caching headers; leave it to your own middleware
```

After an edit, browsers may show the old list until their copy expires.

## Django REST Framework

```bash
pip install "django-world-geo[drf]"
```

```python
from rest_framework import serializers
from world_geo.serializer_fields import CountryField, LocationSerializerMixin, SubdivisionField

class CustomerSerializer(LocationSerializerMixin, serializers.ModelSerializer):
    country = CountryField()                                    # "NG"
    state = SubdivisionField(required=False, allow_null=True)   # "NG-LA"
    ships_to = CountryField(many=True)                          # ["GH", "KE"], for a CountriesField

    class Meta:
        model = Customer
        fields = ["name", "country", "state", "ships_to"]
```

- **Codes in and out.** `CountryField` reads and writes the alpha-2 code, and `SubdivisionField` the ISO 3166-2 code. Input is case-insensitive and also accepts an object with a `code` key, so a client can send back exactly what it received. `SubdivisionField` also takes the numeric `id` from the `/states/` endpoint, so a frontend can post the value straight from the chained dropdown.
- **Names too:** `CountryField(country_dict=True)` returns `{"code": "NG", "name": "Nigeria", "flag": "🇳🇬"}`, and `SubdivisionField(subdivision_dict=True)` returns `{"code": "NG-LA", "name": "Lagos", "type": "State"}`. Names follow the active language.
- **Checked against the country:** `LocationSerializerMixin` rejects a state that isn't in the chosen country. On a partial update it compares against the saved record, so sending only `{"state": "US-TX"}` for a Nigerian customer still fails. Rename the fields with `world_geo_fields`, as on the form mixin.
- **Same rules as the forms:** retired codes and countries left out by `WORLD_GEO_ONLY` are rejected with a clear message, such as `“QQ” is not a valid country code.`
- **Browsable API:** the dropdowns list translated names and post codes.

Works with DRF 3.15 and later. (DRF 3.18 needs Django 5.2 or later; on Django 4.2, pip installs an earlier DRF for you.)

## Translations

Country and state names follow the active language, the same way Django's own text does. Turn on `LocaleMiddleware` and users see "Allemagne" in French, "Deutschland" in German and "ドイツ" in Japanese, in the dropdowns and the JSON endpoints alike:

```python
MIDDLEWARE = [
    ...,
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    ...,
]
```

- **Coverage:** country names exist in 84 of the languages Django supports, and in 70 of them iso-codes translates at least 90% of the countries. A name spelled the same as in English, such as Nigeria in French, needs no translation. State and province names are patchier: there are thousands in Ukrainian, Hindi, Tamil, Belarusian and Chinese, hundreds in French, German and Italian, and none in some languages. A missing name falls back to English, and a regional language such as `es-mx` falls back to `es` first.
- **Sorting:** dropdowns and endpoints sort by the translated name and ignore accents, so "Ägypten" comes before "Bahamas" in German. `WORLD_GEO_FIRST` countries stay on top.
- **In code:** `country.name` stays the English name you filter on, and `country.translated_name` (or `str(country)`) is the name in the active language. The same goes for `Subdivision`. The country detail endpoint returns both `name` and `translated_name`.
- **Your own wording:** a translation in your project's `LOCALE_PATHS` wins over the bundled one. Use `msgctxt "country"` or `msgctxt "subdivision"`, because one English name can mean both: in Russian, Georgia the country is Грузия but Georgia the US state is Джорджия.
- **Caching:** responses carry `Vary: Accept-Language`, so a shared cache keeps one copy per language. If your site picks the language from a cookie or session rather than the browser's language, set `WORLD_GEO_CACHE_SECONDS = 0` or use `i18n_patterns`, so a CDN can't serve one user's language to another.

## Model fields

- `Country`: `code` (primary key, `"NG"`), `alpha3`, `numeric`, `name` (common name, e.g. "Taiwan"), `iso_name`, `official_name`, `slug`, `flag`, `capital`, `continent`, `tld`, `currency_code`, `currency_name`, `phone_code`, `languages`, `postal_code_format`, `postal_code_regex`, `population`, `area_km2`, `neighbours`, `retired`
  - helpers: `translated_name`, `language_list`, `phone_codes`, `postal_code_is_valid("100001")`
- `Subdivision`: `country`, `code` (`"NG-LA"`), `name`, `type`, `parent`, `retired`, and `translated_name`
- Both have `.objects.current()`, which leaves out retired rows.

## Moving from django-countries

Because both packages store the same two-letter codes, existing data carries over. Keep `django-countries` installed until the migration has run everywhere, since your earlier migrations import it.

1. Add `world_geo` to `INSTALLED_APPS` and run `migrate`.
2. Change the model. Keep the column name with `db_column`:

   ```python
   from world_geo.fields import CountriesField, CountryField

   country = CountryField(null=True, blank=True, db_column="country")
   markets = CountriesField()     # was CountryField(multiple=True)
   ```

3. Write the migration by hand rather than with `makemigrations`. django-countries stores a blank value as `""`, which a foreign key can't hold, so it becomes `NULL` first:

   ```python
   from django.db import migrations, models
   import world_geo.fields


   def blanks_to_null(apps, schema_editor):
       apps.get_model("shop", "Shop").objects.filter(country="").update(country=None)


   def copy_markets(apps, schema_editor):
       Shop = apps.get_model("shop", "Shop")
       for shop in Shop.objects.exclude(old_markets=""):
           shop.markets.set([c.code for c in shop.old_markets])


   class Migration(migrations.Migration):
       dependencies = [("shop", "0007_previous"), ("world_geo", "0002_load_data")]

       operations = [
           # A single country: allow NULL, blank -> NULL, then make it a foreign key.
           migrations.AlterField("shop", "country", models.CharField(max_length=2, null=True, blank=True)),
           migrations.RunPython(blanks_to_null, migrations.RunPython.noop),
           migrations.AlterField("shop", "country", world_geo.fields.CountryField(
               null=True, blank=True, db_column="country",
               on_delete=models.PROTECT, related_name="+", to="world_geo.country")),
           # multiple=True: add the join table, copy "GH,KE" into it, drop the text column.
           migrations.RenameField("shop", "markets", "old_markets"),
           migrations.AddField("shop", "markets", world_geo.fields.CountriesField(
               blank=True, related_name="+", to="world_geo.country")),
           migrations.RunPython(copy_markets, migrations.RunPython.noop),
           migrations.RemoveField("shop", "old_markets"),
       ]
   ```

   Run `makemigrations --check` afterwards: it should report no changes.

4. Swap `country.name` and `country.code` lookups as needed. Both still exist; `country.flag` is now the emoji, not an image URL.

If a row holds a code that isn't in ISO 3166-1 (for example a custom `XK` for Kosovo), add that country to `Country` before migrating, or the foreign key will refuse it.

## Development

```bash
pip install -e ".[test]" && pytest
```

The tests use SQLite unless told otherwise. To run them against PostgreSQL or MySQL, install the driver and point them at a server; the user needs permission to create the `test_world_geo` database:

```bash
pip install "psycopg[binary]"
DB_ENGINE=postgresql DB_USER=postgres DB_PASSWORD=secret DB_PORT=5432 pytest
```

```bash
pip install mysqlclient
DB_ENGINE=mysql DB_USER=root DB_PASSWORD=secret DB_PORT=3306 pytest
```

The tests check the counts against ISO 3166, metadata for sample countries, that the import is idempotent and retires rather than deletes, the fields, the endpoints, the settings, form validation, the admin, and that Django's system checks are clean on each database.

To rebuild the dataset from source, follow the steps at the top of `tools/build_data.py`, then `tools/build_translations.py` for the translations.

## Roadmap

- Cities, as an optional download from GeoNames
- Plugging django-naija-geo's LGAs and wards in under Nigeria's states

## Licence

The code is MIT. The bundled data is LGPL-2.1-or-later (ISO 3166 lists from Debian iso-codes) and CC-BY 4.0 (country details from GeoNames). See `NOTICE`.
