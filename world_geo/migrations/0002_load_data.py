"""Load the bundled countries and subdivisions, so `migrate` is all a project needs.

Your own migrations that add a CountryField to existing rows (for example when moving
from django-countries) can depend on this one to be sure every country exists.
"""

from django.db import migrations


def load(apps, schema_editor):
    from world_geo.loader import load

    load(apps=apps)


class Migration(migrations.Migration):
    dependencies = [("world_geo", "0001_initial")]

    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
