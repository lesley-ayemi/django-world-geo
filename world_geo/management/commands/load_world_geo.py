from django.core.management.base import BaseCommand

from world_geo.loader import load


class Command(BaseCommand):
    help = "Load or update every country and ISO 3166-2 subdivision from the bundled dataset."

    def handle(self, *args, **options):
        load(stdout=self.stdout)
        self.stdout.write(self.style.SUCCESS("World geography is up to date."))
