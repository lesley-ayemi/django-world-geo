from django.urls import path

from . import views

app_name = "world_geo"

urlpatterns = [
    path("countries/", views.countries, name="countries"),
    path("countries/<str:code>/", views.country, name="country"),
    path("states/", views.states, name="states"),
]
