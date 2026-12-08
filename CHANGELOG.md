# Changelog

All notable changes to django-world-geo are listed here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [semantic versioning](https://semver.org/).

## [Unreleased]

## [0.4.0] - 2026-12-08

### Added

- Django REST Framework fields in `world_geo.serializer_fields`. `CountryField` (also `many=True`, for a `CountriesField`) reads and writes alpha-2 codes, and `SubdivisionField` ISO 3166-2 codes. Input is case-insensitive, and `country_dict` and `subdivision_dict` return names in the active language. `LocationSerializerMixin` rejects a state from another country, including on partial updates. Install with `pip install "django-world-geo[drf]"`.

## [0.3.0] - 2026-12-08

### Added

- Translated country names in 84 languages, and state and province names where iso-codes has them. Names follow the active language in forms, the JSON endpoints and `str()`, and fall back to English.
- `Country.translated_name` and `Subdivision.translated_name`. The country detail endpoint also returns `translated_name`.

### Changed

- Dropdowns and the JSON endpoints sort by the translated name, ignoring accents. `WORLD_GEO_FIRST` countries still come first.
- `str(country)` and `str(subdivision)` return the translated name. `name` is still the English name stored in the database.
- The JSON endpoints add `Vary: Accept-Language` when internationalisation is on.
- The wheel is now about 1.5 MB, because it includes the translations.

## [0.2.0] - 2026-12-08

### Added

- The JSON endpoints send `Cache-Control` and `ETag` headers, so browsers and CDNs reuse responses for a day and then revalidate with a `304 Not Modified`. Change the time with the new `WORLD_GEO_CACHE_SECONDS` setting, or set it to `None` to turn the headers off.

## [0.1.1] - 2026-12-08

### Added

- The tests now run on PostgreSQL 17 and MySQL 8.4 as well as SQLite, on the oldest and newest supported Django.
- Notes in the README on the character set and collation MySQL needs.

### Fixed

- Django no longer warns `models.W036` on MySQL about the conditional unique constraints on `Country`, which MySQL can't create. The loader keeps those values unique there instead.

## [0.1.0] - 2026-12-08

First release.

### Added

- `Country` model for all 249 ISO 3166-1 countries, keyed by alpha-2 code, with alpha-3 and numeric codes, common and official names, flag emoji, capital, continent, TLD, currency, dialling code, languages, postal-code format and pattern, population, area and neighbours.
- `Subdivision` model for all 5,046 ISO 3166-2 subdivisions, with type and parent for two-level countries.
- Data loads during `migrate`. `load_world_geo` refreshes it, and entries ISO withdraws are marked `retired` instead of deleted.
- `CountryField` and `CountriesField` shortcuts, and an abstract `Address` model with country and state.
- `ChainedLocationMixin` and `LocationForm`: country → state dropdowns without jQuery, with server-side validation.
- `WORLD_GEO_ONLY` and `WORLD_GEO_FIRST` settings.
- JSON endpoints: `countries/`, `countries/<code>/` and `states/?country=<code>`.
- Admin pages for both models.
- A guide to moving from django-countries.
- Support for Django 4.2, 5.2, 6.0 and 6.1 on Python 3.10 to 3.14.

[Unreleased]: https://github.com/lesley-ayemi/django-world-geo/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/lesley-ayemi/django-world-geo/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/lesley-ayemi/django-world-geo/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/lesley-ayemi/django-world-geo/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/lesley-ayemi/django-world-geo/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/lesley-ayemi/django-world-geo/releases/tag/v0.1.0
