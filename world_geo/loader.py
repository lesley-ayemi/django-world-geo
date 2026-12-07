"""Load the bundled ISO 3166 dataset into the database. Safe to run repeatedly.

Rows that have disappeared from ISO 3166 are not deleted, because your own records may
still point at them. They are marked ``retired=True`` instead, which takes them out of
dropdowns and the JSON endpoints. A row that comes back is un-retired.
"""

import json
from importlib import resources

from django.db import transaction

FIELDS = [
    "alpha3", "numeric", "name", "iso_name", "official_name", "slug", "flag", "capital", "continent",
    "tld", "currency_code", "currency_name", "phone_code", "languages", "postal_code_format",
    "postal_code_regex", "population", "area_km2",
]


def read_dataset():
    with resources.files("world_geo").joinpath("data/world.json").open(encoding="utf-8") as fh:
        return json.load(fh)


@transaction.atomic
def load(apps=None, stdout=None):
    """Create or update every country and subdivision.

    ``apps`` is the app registry; data migrations pass their historical one.
    """
    if apps is None:
        from django.apps import apps
    Country = apps.get_model("world_geo", "Country")
    Subdivision = apps.get_model("world_geo", "Subdivision")
    say = stdout.write if stdout else (lambda *_: None)
    data = read_dataset()

    # Countries. Retire missing ones first: the unique constraints only cover current
    # countries, so this frees their alpha-3, numeric code and name for reuse.
    incoming = {row["code"]: row for row in data["countries"]}
    existing = {c.code: c for c in Country.objects.all()}
    Country.objects.exclude(code__in=incoming).update(retired=True)

    new, changed = [], []
    for code, row in incoming.items():
        country = existing.get(code)
        values = {f: row[f] for f in FIELDS}
        if country is None:
            new.append(Country(code=code, retired=False, **values))
        else:
            for f, v in values.items():
                setattr(country, f, v)
            country.retired = False
            changed.append(country)
    Country.objects.bulk_create(new)
    Country.objects.bulk_update(changed, FIELDS + ["retired"])
    retired = sum(1 for code in existing if code not in incoming)
    say(f"Countries: {len(incoming)} ({len(new)} new, {retired} retired)")

    # Neighbours: rebuild the join table from scratch; it is small.
    Through = Country.neighbours.through
    Through.objects.all().delete()
    Through.objects.bulk_create(
        [
            Through(from_country_id=code, to_country_id=other)
            for code, row in incoming.items()
            for other in row["neighbours"]
        ]
    )

    # Subdivisions, then their parents once every row exists.
    rows = {row["code"]: row for row in data["subdivisions"]}
    existing = {s.code: s for s in Subdivision.objects.all()}
    new, changed = [], []
    for code, row in rows.items():
        sub = existing.get(code)
        if sub is None:
            sub = Subdivision(code=code)
            new.append(sub)
        else:
            changed.append(sub)
        sub.country_id = code[:2]
        sub.name, sub.type, sub.retired = row["name"], row["type"], False
    gone = [s for code, s in existing.items() if code not in rows]
    for sub in gone:
        sub.retired = True
    Subdivision.objects.bulk_create(new, batch_size=1000)
    Subdivision.objects.bulk_update(changed + gone, ["country", "name", "type", "retired"], batch_size=1000)

    ids = dict(Subdivision.objects.values_list("code", "pk"))
    linked = []
    for sub in Subdivision.objects.all():
        row = rows.get(sub.code)
        parent_id = ids[row["parent"]] if row and row["parent"] else None
        if row and sub.parent_id != parent_id:
            sub.parent_id = parent_id
            linked.append(sub)
    Subdivision.objects.bulk_update(linked, ["parent"], batch_size=1000)
    say(f"Subdivisions: {len(rows)} ({len(new)} new, {len(gone)} retired)")
