from django.contrib import admin
from django.urls import include, path

from shop import views

urlpatterns = [
    path("", views.customer, name="customer"),
    path("admin/", admin.site.urls),
    path("world-geo/", include("world_geo.urls")),
]
