"""Views and HTMX fragments for managing devices (Geräte) and consumable materials."""

from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import ist_extern, kann_preise_sehen, kann_projekt_sehen
from inventory import services
from inventory.models import Geraet, GeraeteEinsatz, GeraetStatus, Material
from projects.models import Auftrag


@login_required
def bestand_liste_view(request: HttpRequest) -> HttpResponse:
    """Display devices and materials scoped to the user's Standort; hide prices from Außendienst."""
    if ist_extern(request.user):
        raise PermissionDenied("Externe Benutzer haben keinen Zugriff auf den Lagerbestand.")

    geraete = Geraet.objects.select_related("standort", "aktueller_auftrag").all()
    materialien = Material.objects.select_related("standort").all()
    if request.user.standort_id:
        geraete = geraete.filter(standort_id=request.user.standort_id)
        materialien = materialien.filter(standort_id=request.user.standort_id)

    return render(
        request,
        "inventory/bestand_liste.html",
        {
            "geraete": geraete,
            "materialien": materialien,
            "kann_preise": kann_preise_sehen(request.user),
        },
    )


@login_required
def geraet_aufstellen_view(request: HttpRequest, auftrag_id: int) -> HttpResponse:
    """HTMX/POST endpoint deploying an available device onto an Auftrag."""
    if request.method != "POST":
        return HttpResponse(status=405)
    auftrag = get_object_or_404(Auftrag.objects.select_related("projekt"), pk=auftrag_id)
    if not kann_projekt_sehen(request.user, auftrag.projekt) or ist_extern(request.user):
        raise PermissionDenied("Keine Berechtigung.")

    geraet_id = request.POST.get("geraet_id")
    notiz = request.POST.get("notiz", "").strip()
    fehler = ""
    if geraet_id:
        geraet = get_object_or_404(Geraet, pk=geraet_id)
        try:
            services.geraet_aufstellen(request.user, geraet, auftrag, notiz=notiz)
        except ValidationError as exc:
            fehler = str(exc)

    if request.htmx:
        verfuegbar = Geraet.objects.filter(
            standort=auftrag.projekt.standort,
            status=GeraetStatus.VERFUEGBAR,
        )
        return render(
            request,
            "inventory/partials/geraete_auftrag_liste.html",
            {
                "auftrag": auftrag,
                "geraete_einsaetze": auftrag.geraete_einsaetze.select_related("geraet"),
                "verfuegbare_geraete": verfuegbar,
                "fehler": fehler,
            },
        )
    return redirect("projects:auftrag_detail", auftrag_id=auftrag.id)


@login_required
def geraet_abbauen_view(request: HttpRequest, einsatz_id: int) -> HttpResponse:
    """HTMX/POST endpoint taking down an active device deployment."""
    if request.method != "POST":
        return HttpResponse(status=405)
    einsatz = get_object_or_404(
        GeraeteEinsatz.objects.select_related("auftrag", "auftrag__projekt"),
        pk=einsatz_id,
    )
    auftrag = einsatz.auftrag
    fehler = ""
    try:
        services.geraet_abbauen(request.user, einsatz)
    except ValidationError as exc:
        fehler = str(exc)

    if request.htmx:
        verfuegbar = Geraet.objects.filter(
            standort=auftrag.projekt.standort,
            status=GeraetStatus.VERFUEGBAR,
        )
        return render(
            request,
            "inventory/partials/geraete_auftrag_liste.html",
            {
                "auftrag": auftrag,
                "geraete_einsaetze": auftrag.geraete_einsaetze.select_related("geraet"),
                "verfuegbare_geraete": verfuegbar,
                "fehler": fehler,
            },
        )
    return redirect("projects:auftrag_detail", auftrag_id=auftrag.id)


@login_required
def material_verbrauchen_view(request: HttpRequest, auftrag_id: int) -> HttpResponse:
    """HTMX/POST endpoint logging material consumption against an Auftrag."""
    if request.method != "POST":
        return HttpResponse(status=405)
    auftrag = get_object_or_404(Auftrag.objects.select_related("projekt"), pk=auftrag_id)
    if not kann_projekt_sehen(request.user, auftrag.projekt) or ist_extern(request.user):
        raise PermissionDenied("Keine Berechtigung.")

    fehler = ""
    material_id = request.POST.get("material_id")
    raw_menge = request.POST.get("menge", "0").replace(",", ".")
    try:
        menge = Decimal(raw_menge)
        if material_id:
            material = get_object_or_404(Material, pk=material_id)
            services.material_verbrauchen(request.user, material, auftrag, menge=menge)
    except (InvalidOperation, ValidationError) as exc:
        fehler = str(exc)

    if request.htmx:
        return render(
            request,
            "inventory/partials/material_auftrag_liste.html",
            {
                "auftrag": auftrag,
                "material_verbraeuche": auftrag.material_verbraeuche.select_related("material"),
                "materialien": Material.objects.filter(standort=auftrag.projekt.standort),
                "kann_preise": kann_preise_sehen(request.user),
                "fehler": fehler,
            },
        )
    return redirect("projects:auftrag_detail", auftrag_id=auftrag.id)
