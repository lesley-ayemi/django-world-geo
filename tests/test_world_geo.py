import io
import json
import re

import pytest
from django import forms
from django.contrib.auth.models import User
from django.core import checks
from django.core.management import call_command
from django.db import connection
from django.utils import translation

from tests.models import Customer, Supplier
from world_geo import loader
from world_geo.forms import ChainedLocationMixin, LocationForm
from world_geo.models import Country, Subdivision

pytestmark = pytest.mark.django_db


# --- Data -------------------------------------------------------------------------------

def test_migrate_loads_every_country_and_subdivision():
    assert Country.objects.count() == 249
    assert Subdivision.objects.count() == 5046
    assert not Country.objects.filter(retired=True).exists()


@pytest.mark.parametrize(
    "code,top_level",
    [("NG", 37), ("US", 57), ("DE", 16), ("IN", 36), ("GB", 4), ("FR", 26), ("AW", 0)],
)
def test_top_level_subdivision_counts(code, top_level):
    assert Subdivision.objects.filter(country_id=code, parent__isnull=True).count() == top_level


def test_country_metadata():
    ng = Country.objects.get(code="NG")
    assert (ng.alpha3, ng.numeric, ng.flag) == ("NGA", "566", "🇳🇬")
    assert (ng.capital, ng.continent, ng.get_continent_display()) == ("Abuja", "AF", "Africa")
    assert (ng.currency_code, ng.currency_name, ng.phone_code, ng.tld) == ("NGN", "Naira", "+234", ".ng")
    assert ng.language_list == ["en-NG", "ha", "yo", "ig", "ff"]
    assert set(ng.neighbours.values_list("code", flat=True)) == {"BJ", "CM", "NE", "TD"}
    assert "NG" in Country.objects.get(code="BJ").neighbours.values_list("code", flat=True)


def test_common_names_are_used_and_iso_names_kept():
    tw = Country.objects.get(code="TW")
    assert tw.name == "Taiwan"
    assert tw.iso_name == "Taiwan, Province of China"


def test_multiple_dial_codes():
    assert Country.objects.get(code="DO").phone_codes == ["+1-809", "+1-829"]


def test_postal_code_validation():
    ng, gb = Country.objects.get(code="NG"), Country.objects.get(code="GB")
    assert ng.postal_code_is_valid("100001")
    assert not ng.postal_code_is_valid("1000")
    assert gb.postal_code_is_valid("sw1a 1aa")
    assert Country.objects.get(code="AO").postal_code_is_valid("anything")  # no postal codes


def test_subdivision_names_are_clean_and_parents_link():
    assert Subdivision.objects.get(code="GB-WLS").name == "Wales"
    assert not Subdivision.objects.filter(name__contains="[").exists()
    paris = Subdivision.objects.get(code="FR-75C")
    assert paris.parent.code == "FR-IDF"
    assert paris.parent.country_id == "FR"


# --- Loader -----------------------------------------------------------------------------

def test_loader_is_idempotent():
    call_command("load_world_geo", stdout=io.StringIO())
    assert Country.objects.count() == 249
    assert Subdivision.objects.count() == 5046
    assert Country.neighbours.through.objects.filter(from_country_id="NG").count() == 4


def test_loader_restores_edited_values():
    Country.objects.filter(code="NG").update(capital="Lagos")
    Subdivision.objects.filter(code="NG-LA").update(name="Eko")
    loader.load()
    assert Country.objects.get(code="NG").capital == "Abuja"
    assert Subdivision.objects.get(code="NG-LA").name == "Lagos"


def test_removed_entries_are_retired_not_deleted(monkeypatch):
    customer = Customer.objects.create(name="Ada", country_id="NG", state=Subdivision.objects.get(code="NG-LA"))
    data = loader.read_dataset()
    data["countries"] = [c for c in data["countries"] if c["code"] != "NG"]
    for c in data["countries"]:
        c["neighbours"] = [n for n in c["neighbours"] if n != "NG"]
    data["subdivisions"] = [s for s in data["subdivisions"] if s["code"] != "NG-LA"]
    # A new country reusing Nigeria's alpha-3 and name must not clash with the retired row.
    data["countries"].append(dict(next(c for c in loader.read_dataset()["countries"] if c["code"] == "NG"), code="QN"))
    monkeypatch.setattr(loader, "read_dataset", lambda: data)
    loader.load()

    customer.refresh_from_db()
    assert customer.country.retired and customer.state.retired
    assert customer.country.name == "Nigeria"
    assert not Country.objects.current().filter(code="NG").exists()
    assert Country.objects.current().get(alpha3="NGA").code == "QN"

    monkeypatch.undo()
    loader.load()
    Country.objects.filter(code="QN").delete()
    assert not Country.objects.get(code="NG").retired
    assert not Subdivision.objects.get(code="NG-LA").retired


# --- Fields -----------------------------------------------------------------------------

def test_country_field_stores_the_alpha2_code():
    supplier = Supplier.objects.create(name="Acme", country_id="GH")
    with connection.cursor() as cursor:
        cursor.execute("SELECT country_id FROM tests_supplier WHERE id = %s", [supplier.pk])
        assert cursor.fetchone()[0] == "GH"
    assert supplier.country.currency_code == "GHS"


def test_countries_field_is_a_real_relation():
    a = Supplier.objects.create(name="A", country_id="NG")
    b = Supplier.objects.create(name="B", country_id="NG")
    a.ships_to.set(["GH", "KE"])
    b.ships_to.set(["ZA"])
    a.sells_in.set(["NG"])
    assert list(Supplier.objects.filter(ships_to="GH")) == [a]
    assert list(Supplier.objects.filter(ships_to__continent="AF").distinct().order_by("name")) == [a, b]
    assert list(Supplier.objects.filter(sells_in__code="NG")) == [a]


# --- JSON endpoints ---------------------------------------------------------------------

def test_countries_endpoint(client):
    rows = client.get("/world-geo/countries/").json()["results"]
    assert len(rows) == 249
    assert {"id": "NG", "name": "Nigeria", "flag": "🇳🇬"} in rows
    africa = client.get("/world-geo/countries/?continent=af").json()["results"]
    assert {r["id"] for r in africa} >= {"NG", "GH", "KE"} and "FR" not in {r["id"] for r in africa}
    assert client.get("/world-geo/countries/?continent=XX").json()["results"] == []


def test_country_detail_endpoint(client):
    data = client.get("/world-geo/countries/ng/").json()
    assert data["phone_code"] == "+234" and data["currency_code"] == "NGN"
    assert data["neighbours"] == ["BJ", "CM", "NE", "TD"]
    assert data["languages"][0] == "en-NG"
    assert data["subdivisions"] == 37
    assert client.get("/world-geo/countries/QQ/").status_code == 404


def test_states_endpoint(client):
    rows = client.get("/world-geo/states/?country=ng").json()["results"]
    assert len(rows) == 37
    lagos = next(r for r in rows if r["code"] == "NG-LA")
    assert lagos["name"] == "Lagos" and lagos["type"] == "State"
    assert len(client.get("/world-geo/states/?country=FR").json()["results"]) == 26
    assert len(client.get("/world-geo/states/?country=FR&all=1").json()["results"]) == 124
    for bad in ["", "N", "NGA", "QQ", "1'"]:
        assert client.get(f"/world-geo/states/?country={bad}").json()["results"] == []
    assert client.post("/world-geo/states/").status_code == 405


def test_only_and_first_settings(client, settings):
    settings.WORLD_GEO_ONLY = ["ng", "GH", "KE", "ZA"]
    settings.WORLD_GEO_FIRST = ["ZA", "NG"]
    ids = [r["id"] for r in client.get("/world-geo/countries/").json()["results"]]
    assert ids == ["ZA", "NG", "GH", "KE"]
    assert client.get("/world-geo/countries/FR/").status_code == 404
    assert client.get("/world-geo/states/?country=FR").json()["results"] == []
    form = LocationForm()
    assert [c.pk for c in form.fields["country"].queryset] == ["ZA", "NG", "GH", "KE"]
    assert not LocationForm({"country": "FR"}).is_valid()


# --- Caching ----------------------------------------------------------------------------

@pytest.mark.parametrize("url", ["/world-geo/countries/", "/world-geo/countries/NG/", "/world-geo/states/?country=NG"])
def test_endpoints_are_browser_cacheable(client, url):
    response = client.get(url)
    assert response.status_code == 200
    assert set(response["Cache-Control"].split(", ")) == {"public", "max-age=86400"}
    assert response["ETag"].startswith('"') and response["ETag"].endswith('"')

    again = client.get(url, HTTP_IF_NONE_MATCH=response["ETag"])
    assert again.status_code == 304
    assert again.content == b""
    assert again["ETag"] == response["ETag"]


def test_etag_changes_when_the_data_does(client):
    before = client.get("/world-geo/states/?country=NG")
    Subdivision.objects.filter(code="NG-LA").update(name="Eko")
    after = client.get("/world-geo/states/?country=NG", HTTP_IF_NONE_MATCH=before["ETag"])
    assert after.status_code == 200
    assert after["ETag"] != before["ETag"]
    assert "Eko" in after.content.decode()


def test_cache_seconds_setting(client, settings):
    settings.WORLD_GEO_CACHE_SECONDS = 0
    response = client.get("/world-geo/countries/")
    assert "max-age=0" in response["Cache-Control"] and response.has_header("ETag")

    settings.WORLD_GEO_CACHE_SECONDS = None
    response = client.get("/world-geo/countries/")
    assert not response.has_header("Cache-Control") and not response.has_header("ETag")


def test_errors_are_not_cached(client):
    response = client.get("/world-geo/countries/QQ/")
    assert response.status_code == 404
    assert not response.has_header("Cache-Control")


# --- Translations -----------------------------------------------------------------------

def test_names_follow_the_active_language():
    de, ga = Country.objects.get(code="DE"), Subdivision.objects.get(code="US-GA")
    with translation.override("fr"):
        assert (str(de), de.translated_name, de.name) == ("Allemagne", "Allemagne", "Germany")
        assert str(Subdivision.objects.get(code="DE-BY")) == "Bavière"
    with translation.override("en"):
        assert str(de) == "Germany"
    # One English name, two meanings: the gettext contexts keep them apart.
    with translation.override("ru"):
        assert str(Country.objects.get(code="GE")) == "Грузия"
        assert str(ga) == "Джорджия"


def test_missing_translations_fall_back():
    with translation.override("es-mx"):  # no es_MX catalogue: Django falls back to es
        assert str(Country.objects.get(code="DE")) == "Alemania"
    with translation.override("yo"):  # no Yoruba names in iso-codes: English
        assert str(Country.objects.get(code="DE")) == "Germany"


def test_endpoints_translate_and_sort_by_the_translated_name(client):
    rows = client.get("/world-geo/countries/", HTTP_ACCEPT_LANGUAGE="de").json()["results"]
    names = [r["name"] for r in rows]
    assert "Deutschland" in names and "Germany" not in names
    assert names.index("Deutschland") < names.index("Frankreich")
    # Accents don't push a name to the end: "Ägypten" sorts with the As.
    assert names.index("Ägypten") < names.index("Bahamas")

    response = client.get("/world-geo/countries/DE/", HTTP_ACCEPT_LANGUAGE="fr")
    assert response.json()["name"] == "Germany" and response.json()["translated_name"] == "Allemagne"
    assert "Accept-Language" in response["Vary"]

    states = client.get("/world-geo/states/?country=DE", HTTP_ACCEPT_LANGUAGE="fr").json()["results"]
    assert "Bavière" in [s["name"] for s in states]
    assert [s["name"] for s in states] == sorted((s["name"] for s in states), key=str.casefold)


def test_etag_differs_per_language(client):
    en = client.get("/world-geo/countries/", HTTP_ACCEPT_LANGUAGE="en")
    fr = client.get("/world-geo/countries/", HTTP_ACCEPT_LANGUAGE="fr", HTTP_IF_NONE_MATCH=en["ETag"])
    assert fr.status_code == 200 and fr["ETag"] != en["ETag"]


def test_form_choices_are_translated_and_sorted(settings):
    settings.WORLD_GEO_FIRST = ["ZA", "NG"]
    with translation.override("fr"):
        labels = [label for value, label in LocationForm().fields["country"].choices if value]
        assert labels[:2] == ["Afrique du Sud", "Nigeria"]  # WORLD_GEO_FIRST, in its own order
        labels = labels[2:]
        assert "Allemagne" in labels
        assert labels.index("Algérie") < labels.index("Allemagne") < labels.index("Belgique")

        form = LocationForm({"country": "DE"})
        states = [label for value, label in form.fields["state"].choices if value]
        assert "Bavière" in states and states == sorted(states, key=str.casefold)
        assert "Bavière" in str(form["state"])


def test_shipped_catalogues():
    from importlib import resources

    locale = resources.files("world_geo").joinpath("locale")
    langs = {p.name for p in locale.iterdir() if p.joinpath("LC_MESSAGES", "django.mo").is_file()}
    assert len(langs) >= 80
    assert {"fr", "de", "es", "ru", "ja", "ar", "zh_Hans", "pt_BR"} <= langs


# --- Forms ------------------------------------------------------------------------------

class CustomerForm(ChainedLocationMixin, forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["name", "country", "state"]


def test_form_accepts_matching_country_and_state():
    lagos = Subdivision.objects.get(code="NG-LA")
    form = CustomerForm({"name": "Ada", "country": "NG", "state": lagos.pk})
    assert form.is_valid(), form.errors
    customer = form.save()
    assert customer.country_id == "NG" and customer.state == lagos


def test_form_rejects_a_state_from_another_country():
    texas = Subdivision.objects.get(code="US-TX")
    form = CustomerForm({"name": "Ada", "country": "NG", "state": texas.pk})
    assert not form.is_valid()
    assert "state" in form.errors


def test_form_rejects_lower_levels_unless_enabled():
    paris = Subdivision.objects.get(code="FR-75C")
    assert not CustomerForm({"name": "A", "country": "FR", "state": paris.pk}).is_valid()

    class AllLevels(CustomerForm):
        world_geo_all_levels = True

    form = AllLevels({"name": "A", "country": "FR", "state": paris.pk})
    assert form.is_valid(), form.errors
    assert "?all=1" in str(form["state"])


def test_form_filters_states_from_the_instance_and_renders_widget():
    customer = Customer.objects.create(name="Ada", country_id="GH")
    form = CustomerForm(instance=customer)
    assert set(form.fields["state"].queryset.values_list("country_id", flat=True)) == {"GH"}
    html = str(form["state"])
    assert 'data-world-geo-parent="id_country"' in html
    assert 'data-world-geo-url="/world-geo/states/"' in html
    assert "world_geo/chained.js" in str(form.media)
    assert not CustomerForm().fields["state"].queryset.exists()


def test_form_field_names_can_be_changed():
    class ShippingForm(ChainedLocationMixin, forms.Form):
        world_geo_fields = {"country": "ship_country", "state": "ship_state"}
        ship_country = forms.ModelChoiceField(queryset=Country.objects.all())
        ship_state = forms.ModelChoiceField(queryset=Subdivision.objects.all())

    texas = Subdivision.objects.get(code="US-TX")
    assert ShippingForm({"ship_country": "US", "ship_state": texas.pk}).is_valid()
    assert not ShippingForm({"ship_country": "CA", "ship_state": texas.pk}).is_valid()


def test_location_form_state_is_optional_for_countries_without_subdivisions():
    assert LocationForm({"country": "AW"}).is_valid()


# --- Admin ------------------------------------------------------------------------------

def test_admin_pages_render(client):
    client.force_login(User.objects.create_superuser("admin", "a@example.com", "x"))
    for url in ["/admin/world_geo/country/", "/admin/world_geo/country/NG/change/",
                "/admin/world_geo/subdivision/", "/admin/world_geo/subdivision/?q=lagos"]:
        assert client.get(url).status_code == 200, url
    assert "Nigeria" in client.get("/admin/world_geo/country/?q=nigeria").content.decode()


# --- Database backends ------------------------------------------------------------------

def test_system_checks_are_clean_on_this_database():
    # On MySQL, Django would otherwise warn (models.W036) about the conditional constraints.
    assert checks.run_checks(databases=["default"]) == []


def test_flag_emoji_round_trip():
    # Needs a 4-byte character set on MySQL (utf8mb4).
    assert Country.objects.filter(flag="🇳🇬").get().code == "NG"


# --- Packaging --------------------------------------------------------------------------

def test_dataset_is_valid_json_with_source():
    data = loader.read_dataset()
    assert "iso-codes" in data["source"] and "GeoNames" in data["source"]
    assert all(re.fullmatch(r"[A-Z]{2}-[A-Z0-9]{1,3}", s["code"]) for s in data["subdivisions"])
    json.dumps(data)
