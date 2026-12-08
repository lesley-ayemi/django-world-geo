import pytest

pytest.importorskip("rest_framework")

from django.utils import translation  # noqa: E402
from rest_framework import serializers  # noqa: E402

from tests.models import Customer, Supplier  # noqa: E402
from world_geo.models import Country, Subdivision  # noqa: E402
from world_geo.serializer_fields import CountryField, LocationSerializerMixin, SubdivisionField  # noqa: E402

pytestmark = pytest.mark.django_db


class CustomerSerializer(LocationSerializerMixin, serializers.ModelSerializer):
    country = CountryField()
    state = SubdivisionField(required=False, allow_null=True)

    class Meta:
        model = Customer
        fields = ["id", "name", "country", "state"]


class SupplierSerializer(serializers.ModelSerializer):
    country = CountryField(country_dict=True)
    ships_to = CountryField(many=True, required=False)

    class Meta:
        model = Supplier
        fields = ["id", "name", "country", "ships_to"]


# --- CountryField -----------------------------------------------------------------------

def test_round_trip_with_codes():
    s = CustomerSerializer(data={"name": "Ada", "country": "NG", "state": "NG-LA"})
    assert s.is_valid(), s.errors
    customer = s.save()
    assert customer.country_id == "NG" and customer.state.code == "NG-LA"
    assert CustomerSerializer(customer).data == {"id": customer.pk, "name": "Ada", "country": "NG", "state": "NG-LA"}


@pytest.mark.parametrize("value", ["ng", " NG ", {"code": "ng", "name": "anything"}])
def test_country_input_is_forgiving(value):
    s = CustomerSerializer(data={"name": "Ada", "country": value})
    assert s.is_valid(), s.errors
    assert s.validated_data["country"].code == "NG"


@pytest.mark.parametrize(
    "value,message",
    [("QQ", "“QQ” is not a valid country code."), ("NGA", "“NGA” is not a valid country code."),
     (566, "Expected a country code such as “NG”, but got int."), ({"name": "Nigeria"}, "but got NoneType")],
)
def test_country_errors(value, message):
    s = CustomerSerializer(data={"name": "Ada", "country": value})
    assert not s.is_valid()
    assert message in str(s.errors["country"][0])


def test_country_respects_only_setting_and_retired(settings):
    settings.WORLD_GEO_ONLY = ["GH"]
    assert not CustomerSerializer(data={"name": "A", "country": "NG"}).is_valid()
    assert CustomerSerializer(data={"name": "A", "country": "gh"}).is_valid()
    settings.WORLD_GEO_ONLY = None
    Country.objects.filter(code="NG").update(retired=True)
    assert not CustomerSerializer(data={"name": "A", "country": "NG"}).is_valid()


def test_country_dict_and_many():
    s = SupplierSerializer(data={"name": "Acme", "country": {"code": "de"}, "ships_to": ["gh", "KE"]})
    assert s.is_valid(), s.errors
    supplier = s.save()
    assert set(supplier.ships_to.values_list("code", flat=True)) == {"GH", "KE"}

    data = SupplierSerializer(supplier).data
    assert data["country"] == {"code": "DE", "name": "Germany", "flag": "🇩🇪"}
    assert sorted(data["ships_to"]) == ["GH", "KE"]
    with translation.override("fr"):
        assert SupplierSerializer(supplier).data["country"]["name"] == "Allemagne"


def test_many_rejects_one_bad_code():
    s = SupplierSerializer(data={"name": "Acme", "country": "DE", "ships_to": ["GH", "QQ"]})
    assert not s.is_valid()
    assert "QQ" in str(s.errors["ships_to"])


def test_null_country_when_allowed():
    class S(serializers.Serializer):
        country = CountryField(allow_null=True, required=False)

    s = S(data={"country": None})
    assert s.is_valid(), s.errors
    assert s.validated_data["country"] is None


# --- SubdivisionField -------------------------------------------------------------------

def test_subdivision_accepts_code_or_endpoint_id():
    lagos = Subdivision.objects.get(code="NG-LA")
    for value in ["ng-la", {"code": "NG-LA"}, lagos.pk]:
        s = CustomerSerializer(data={"name": "Ada", "country": "NG", "state": value})
        assert s.is_valid(), (value, s.errors)
        assert s.validated_data["state"] == lagos


def test_subdivision_errors():
    s = CustomerSerializer(data={"name": "Ada", "country": "NG", "state": "NG-ZZ"})
    assert not s.is_valid()
    assert "“NG-ZZ” is not a valid subdivision code." in str(s.errors["state"][0])
    assert not CustomerSerializer(data={"name": "A", "country": "NG", "state": True}).is_valid()


def test_subdivision_dict():
    class S(serializers.Serializer):
        state = SubdivisionField(subdivision_dict=True)

    bavaria = Subdivision.objects.get(code="DE-BY")
    with translation.override("fr"):
        assert S({"state": bavaria}).data["state"] == {"code": "DE-BY", "name": "Bavière", "type": "Land"}


# --- LocationSerializerMixin ------------------------------------------------------------

def test_mixin_rejects_a_state_from_another_country():
    s = CustomerSerializer(data={"name": "Ada", "country": "NG", "state": "US-TX"})
    assert not s.is_valid()
    assert s.errors["state"] == ["This is not in the selected country."]


def test_mixin_checks_partial_updates_against_the_saved_record():
    customer = Customer.objects.create(name="Ada", country_id="NG", state=Subdivision.objects.get(code="NG-LA"))
    s = CustomerSerializer(customer, data={"state": "US-TX"}, partial=True)
    assert not s.is_valid() and "state" in s.errors
    s = CustomerSerializer(customer, data={"state": "NG-KN"}, partial=True)
    assert s.is_valid(), s.errors
    # Moving country without a state leaves the old one, which no longer fits.
    s = CustomerSerializer(customer, data={"country": "GH"}, partial=True)
    assert not s.is_valid() and "state" in s.errors
    s = CustomerSerializer(customer, data={"country": "GH", "state": None}, partial=True)
    assert s.is_valid(), s.errors


def test_mixin_field_names_can_be_changed():
    class ShippingSerializer(LocationSerializerMixin, serializers.Serializer):
        world_geo_fields = {"country": "ship_country", "state": "ship_state"}
        ship_country = CountryField()
        ship_state = SubdivisionField()

    assert ShippingSerializer(data={"ship_country": "US", "ship_state": "US-TX"}).is_valid()
    s = ShippingSerializer(data={"ship_country": "CA", "ship_state": "US-TX"})
    assert not s.is_valid() and "ship_state" in s.errors


# --- Browsable API ----------------------------------------------------------------------

def test_choices_for_the_browsable_api(settings):
    settings.WORLD_GEO_FIRST = ["NG"]
    with translation.override("de"):
        choices = CountryField().get_choices()
        assert list(choices)[0] == "NG"
        assert choices["DE"] == "Deutschland"
    states = SubdivisionField().get_choices()
    assert states["NG-LA"] == "Lagos (Nigeria)"


def test_api_view_end_to_end(client):
    response = client.post("/api/customers/", {"name": "Ada", "country": "ng", "state": "NG-LA"},
                           content_type="application/json")
    assert response.status_code == 201, response.content
    assert response.json()["country"] == "NG" and response.json()["state"] == "NG-LA"

    response = client.post("/api/customers/", {"name": "Bo", "country": "NG", "state": "US-TX"},
                           content_type="application/json")
    assert response.status_code == 400
    assert response.json() == {"state": ["This is not in the selected country."]}

    # The browsable API renders its form, with countries listed by code and translated name.
    html = client.get("/api/customers/", HTTP_ACCEPT="text/html", HTTP_ACCEPT_LANGUAGE="fr").content.decode()
    assert 'value="DE"' in html and "Allemagne" in html
    assert "NG-LA" in html
