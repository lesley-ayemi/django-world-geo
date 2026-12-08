from django.contrib import admin
from django.urls import include, path

urlpatterns = [path("admin/", admin.site.urls), path("world-geo/", include("world_geo.urls"))]

try:
    from rest_framework import generics
except ImportError:
    pass
else:
    from tests.models import Customer
    from tests.test_drf import CustomerSerializer

    class CustomerList(generics.ListCreateAPIView):
        queryset = Customer.objects.all()
        serializer_class = CustomerSerializer

    urlpatterns.append(path("api/customers/", CustomerList.as_view()))
