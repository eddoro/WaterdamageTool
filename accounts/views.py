"""Views for authentication, user profiles, and Standort-scoped employee management."""

from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from accounts.forms import MitarbeiterForm
from accounts.models import Mitarbeiter, Rolle
from accounts.permissions import kann_benutzer_verwalten, require_permission


class PluviusLoginView(LoginView):
    """Render and process login using the Bootstrap-styled authentication template."""

    template_name = "accounts/login.html"


class PluviusLogoutView(LogoutView):
    """Log out the current user via POST and redirect to the login page."""

    next_page = "accounts:login"


@login_required
def profil_view(request: HttpRequest) -> HttpResponse:
    """Display the authenticated user's profile, Standort, and granted specialist rights."""
    return render(request, "accounts/profil.html", {"benutzer": request.user})


@require_permission(kann_benutzer_verwalten)
def mitarbeiter_liste_view(request: HttpRequest) -> HttpResponse:
    """List employees visible to Management and handle HTMX employee creation."""
    qs = Mitarbeiter.objects.select_related("standort", "benutzer").order_by("nachname", "vorname")
    if request.user.standort_id and request.user.rolle != Rolle.MANAGEMENT:
        qs = qs.filter(standort_id=request.user.standort_id)

    form = MitarbeiterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        if request.htmx:
            qs = Mitarbeiter.objects.select_related("standort", "benutzer").order_by(
                "nachname", "vorname"
            )
            return render(
                request,
                "accounts/partials/mitarbeiter_tabelle.html",
                {"mitarbeiter_liste": qs},
            )
        return redirect("accounts:mitarbeiter_liste")

    template = (
        "accounts/partials/mitarbeiter_tabelle.html"
        if request.htmx and request.method == "GET"
        else "accounts/mitarbeiter_liste.html"
    )
    return render(
        request,
        template,
        {"mitarbeiter_liste": qs, "form": form},
    )
