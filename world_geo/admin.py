from django.contrib import admin
from django.db.models import Count, Q

from .models import Country, Subdivision


@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    list_display = ("flag", "name", "code", "alpha3", "continent", "capital", "currency_code", "phone_code",
                    "subdivision_count", "retired")
    list_display_links = ("name",)
    list_filter = ("continent", "retired")
    search_fields = ("name", "iso_name", "official_name", "code", "alpha3", "capital")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("neighbours",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            _subdivisions=Count("subdivisions", filter=Q(subdivisions__retired=False))
        )

    @admin.display(description="Subdivisions", ordering="_subdivisions")
    def subdivision_count(self, obj):
        return obj._subdivisions


@admin.register(Subdivision)
class SubdivisionAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "type", "country", "parent", "retired")
    list_filter = ("retired", "country__continent")
    search_fields = ("name", "code", "country__name")
    list_select_related = ("country", "parent")
    autocomplete_fields = ("country", "parent")
