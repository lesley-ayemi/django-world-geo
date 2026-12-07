from django.contrib import messages
from django.shortcuts import redirect, render

from .forms import CustomerForm


def customer(request):
    form = CustomerForm(request.POST or None)
    if form.is_valid():
        c = form.save()
        messages.success(request, f"Saved {c.name}: {c.state or '(no state)'}, {c.country} {c.country.flag} "
                                  f"(dial {c.country.phone_code}, pays in {c.country.currency_code})")
        return redirect("customer")
    return render(request, "shop/customer.html", {"form": form})
