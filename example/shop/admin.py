from django.contrib import admin

from .forms import CustomerForm
from .models import Customer


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    form = CustomerForm
    list_display = ("name", "country", "state")
    filter_horizontal = ("ships_to",)
