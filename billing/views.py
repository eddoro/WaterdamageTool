"""Views for quotes, work records, invoices, booking/cancellation, PDF, XML, and DATEV export."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import (
    ist_extern,
    kann_angebot_bearbeiten,
    kann_angebot_sehen,
    kann_buchhaltung,
    kann_projekt_sehen,
    kann_rechnung_bearbeiten,
    kann_rechnung_sehen,
    require_permission,
)
from billing import services
from billing.forms import ArbeitsnachweisForm, PositionForm, RechnungKontoForm
from billing.models import Angebot, Buchungskonto, Rechnung, RechnungStatus, RechnungTyp
from projects.models import Auftrag, Projekt
from projects.services import hole_sichtbare_projekte


@require_permission(kann_angebot_sehen)
def angebot_liste_view(request: HttpRequest) -> HttpResponse:
    """List quotes scoped to projects visible to the requesting user."""
    projekte = hole_sichtbare_projekte(request.user)
    angebote = Angebot.objects.select_related("projekt", "auftrag", "erstellt_von").filter(
        projekt__in=projekte
    )
    return render(
        request,
        "billing/angebot_liste.html",
        {
            "angebote": [
                {"angebot": ang, "netto": services.berechne_angebot_netto(ang)} for ang in angebote
            ],
            "kann_bearbeiten": kann_angebot_bearbeiten(request.user),
        },
    )


@require_permission(kann_angebot_bearbeiten)
def angebot_erstellen_view(request: HttpRequest, projekt_id: int) -> HttpResponse:
    """Create a new quote for a project and redirect to its detail view."""
    if request.method != "POST":
        return HttpResponse(status=405)
    projekt = get_object_or_404(Projekt, pk=projekt_id)
    angebot = services.angebot_erstellen(request.user, projekt)
    return redirect("billing:angebot_detail", angebot_id=angebot.id)


@require_permission(kann_angebot_sehen)
def angebot_detail_view(request: HttpRequest, angebot_id: int) -> HttpResponse:
    """Display quote details, line items, and handle HTMX line item additions."""
    angebot = get_object_or_404(
        Angebot.objects.select_related("projekt", "projekt__kunde", "auftrag"),
        pk=angebot_id,
    )
    if not kann_projekt_sehen(request.user, angebot.projekt):
        raise PermissionDenied("Kein Zugriff auf dieses Angebot.")

    form = PositionForm(request.POST or None)
    if request.method == "POST":
        if not kann_angebot_bearbeiten(request.user):
            raise PermissionDenied("Recht 'Angebote' erforderlich.")
        if form.is_valid():
            services.angebot_position_hinzufuegen(
                request.user,
                angebot,
                beschreibung=form.cleaned_data["beschreibung"],
                menge=form.cleaned_data["menge"],
                einheit=form.cleaned_data["einheit"],
                einzelpreis=form.cleaned_data["einzelpreis"],
            )
            if request.htmx:
                return render(
                    request,
                    "billing/partials/angebot_positionen.html",
                    {
                        "angebot": angebot,
                        "positionen": angebot.positionen.all(),
                        "netto": services.berechne_angebot_netto(angebot),
                    },
                )
            return redirect("billing:angebot_detail", angebot_id=angebot.id)

    return render(
        request,
        "billing/angebot_detail.html",
        {
            "angebot": angebot,
            "positionen": angebot.positionen.all(),
            "netto": services.berechne_angebot_netto(angebot),
            "form": form,
            "kann_bearbeiten": kann_angebot_bearbeiten(request.user),
            "kann_rechnung": kann_rechnung_bearbeiten(request.user),
            "buchungskonten": Buchungskonto.objects.filter(aktiv=True),
        },
    )


@require_permission(kann_rechnung_bearbeiten)
def angebot_zu_rechnung_view(request: HttpRequest, angebot_id: int) -> HttpResponse:
    """Convert a quote into a draft invoice and redirect to the invoice detail page."""
    if request.method != "POST":
        return HttpResponse(status=405)
    angebot = get_object_or_404(Angebot.objects.select_related("projekt"), pk=angebot_id)
    konto_id = request.POST.get("buchungskonto_id")
    konto = get_object_or_404(Buchungskonto, pk=konto_id) if konto_id else None
    try:
        rechnung = services.angebot_in_rechnung_umwandeln(
            request.user, angebot, buchungskonto=konto
        )
        return redirect("billing:rechnung_detail", rechnung_id=rechnung.id)
    except ValidationError as exc:
        messages.error(request, str(exc))
        return redirect("billing:angebot_detail", angebot_id=angebot.id)


@login_required
def arbeitsnachweis_erstellen_view(request: HttpRequest, auftrag_id: int) -> HttpResponse:
    """Create a work record on an Auftrag (allowed for field staff without exposing prices)."""
    if request.method != "POST":
        return HttpResponse(status=405)
    auftrag = get_object_or_404(Auftrag.objects.select_related("projekt"), pk=auftrag_id)
    if not kann_projekt_sehen(request.user, auftrag.projekt) or ist_extern(request.user):
        raise PermissionDenied("Keine Berechtigung.")

    form = ArbeitsnachweisForm(request.POST)
    if form.is_valid():
        services.arbeitsnachweis_erstellen(
            request.user,
            auftrag,
            mitarbeiter=form.cleaned_data["mitarbeiter"],
            datum=form.cleaned_data["datum"],
            stunden=form.cleaned_data["stunden"],
            beschreibung=form.cleaned_data["beschreibung"],
        )
    return redirect("projects:auftrag_detail", auftrag_id=auftrag.id)


@require_permission(kann_rechnung_sehen)
def rechnung_liste_view(request: HttpRequest) -> HttpResponse:
    """List invoices with computed totals and reminder levels (never accessible to Außendienst)."""
    projekte = hole_sichtbare_projekte(request.user)
    rechnungen = (
        Rechnung.objects.select_related("projekt", "kunde", "buchungskonto")
        .prefetch_related("positionen")
        .filter(projekt__in=projekte)
    )
    eintraege = [
        {
            "rechnung": rech,
            "summen": services.berechne_rechnung_summen(rech),
            "mahnstufe": services.berechne_mahnstufe(rech),
        }
        for rech in rechnungen
    ]
    return render(
        request,
        "billing/rechnung_liste.html",
        {
            "eintraege": eintraege,
            "kann_bearbeiten": kann_rechnung_bearbeiten(request.user),
            "kann_buchhaltung": kann_buchhaltung(request.user),
        },
    )


@require_permission(kann_rechnung_bearbeiten)
def rechnung_erstellen_view(request: HttpRequest, projekt_id: int) -> HttpResponse:
    """Create a new draft invoice for a project."""
    if request.method != "POST":
        return HttpResponse(status=405)
    projekt = get_object_or_404(Projekt, pk=projekt_id)
    rechnung = services.rechnung_erstellen(request.user, projekt)
    return redirect("billing:rechnung_detail", rechnung_id=rechnung.id)


@require_permission(kann_rechnung_sehen)
def rechnung_detail_view(request: HttpRequest, rechnung_id: int) -> HttpResponse:
    """Display invoice details, booking account assignment, line items, and reminder level."""
    rechnung = get_object_or_404(
        Rechnung.objects.select_related("projekt", "projekt__standort", "kunde", "buchungskonto"),
        pk=rechnung_id,
    )
    if not kann_projekt_sehen(request.user, rechnung.projekt):
        raise PermissionDenied("Kein Zugriff auf diese Rechnung.")

    pos_form = PositionForm()
    konto_form = RechnungKontoForm(instance=rechnung)

    if request.method == "POST":
        if not kann_rechnung_bearbeiten(request.user):
            raise PermissionDenied("Recht 'Rechnungen' erforderlich.")
        action = request.POST.get("action")
        if action == "set_konto":
            konto_form = RechnungKontoForm(request.POST, instance=rechnung)
            if konto_form.is_valid():
                try:
                    konto_form.save()
                except ValidationError as exc:
                    messages.error(request, str(exc))
                return redirect("billing:rechnung_detail", rechnung_id=rechnung.id)
        else:
            pos_form = PositionForm(request.POST)
            if pos_form.is_valid():
                try:
                    services.rechnung_position_hinzufuegen(
                        request.user,
                        rechnung,
                        beschreibung=pos_form.cleaned_data["beschreibung"],
                        menge=pos_form.cleaned_data["menge"],
                        einheit=pos_form.cleaned_data["einheit"],
                        einzelpreis=pos_form.cleaned_data["einzelpreis"],
                    )
                except ValidationError as exc:
                    messages.error(request, str(exc))
                if request.htmx:
                    return render(
                        request,
                        "billing/partials/rechnung_positionen.html",
                        {
                            "rechnung": rechnung,
                            "positionen": rechnung.positionen.all(),
                            "summen": services.berechne_rechnung_summen(rechnung),
                        },
                    )
                return redirect("billing:rechnung_detail", rechnung_id=rechnung.id)

    return render(
        request,
        "billing/rechnung_detail.html",
        {
            "rechnung": rechnung,
            "positionen": rechnung.positionen.all(),
            "summen": services.berechne_rechnung_summen(rechnung),
            "mahnstufe": services.berechne_mahnstufe(rechnung),
            "pos_form": pos_form,
            "konto_form": konto_form,
            "kann_bearbeiten": kann_rechnung_bearbeiten(request.user),
            "ist_entwurf": rechnung.status == RechnungStatus.DRAFT,
        },
    )


@require_permission(kann_rechnung_bearbeiten)
def rechnung_buchen_view(request: HttpRequest, rechnung_id: int) -> HttpResponse:
    """Book a draft invoice after validating account number and line items."""
    if request.method != "POST":
        return HttpResponse(status=405)
    rechnung = get_object_or_404(Rechnung, pk=rechnung_id)
    try:
        services.rechnung_buchen(request.user, rechnung)
        messages.success(request, "Rechnung erfolgreich gebucht.")
    except ValidationError as exc:
        messages.error(request, str(exc))
    return redirect("billing:rechnung_detail", rechnung_id=rechnung.id)


@require_permission(kann_rechnung_bearbeiten)
def rechnung_sperren_view(request: HttpRequest, rechnung_id: int) -> HttpResponse:
    """Lock a booked invoice against any further state changes."""
    if request.method != "POST":
        return HttpResponse(status=405)
    rechnung = get_object_or_404(Rechnung, pk=rechnung_id)
    try:
        services.rechnung_sperren(request.user, rechnung)
        messages.success(request, "Rechnung gesperrt.")
    except ValidationError as exc:
        messages.error(request, str(exc))
    return redirect("billing:rechnung_detail", rechnung_id=rechnung.id)


@require_permission(kann_rechnung_bearbeiten)
def rechnung_stornieren_view(request: HttpRequest, rechnung_id: int) -> HttpResponse:
    """Create a Storno or Gutschrift correction document for a booked/locked invoice."""
    if request.method != "POST":
        return HttpResponse(status=405)
    rechnung = get_object_or_404(Rechnung, pk=rechnung_id)
    typ = request.POST.get("typ", RechnungTyp.STORNO)
    grund = request.POST.get("grund", "").strip()
    try:
        korrektur = services.rechnung_stornieren(request.user, rechnung, typ=typ, grund=grund)
        messages.success(
            request, f"{korrektur.get_typ_display()} {korrektur.rechnungsnummer} erstellt."
        )
        return redirect("billing:rechnung_detail", rechnung_id=korrektur.id)
    except ValidationError as exc:
        messages.error(request, str(exc))
        return redirect("billing:rechnung_detail", rechnung_id=rechnung.id)


@require_permission(kann_rechnung_sehen)
def rechnung_pdf_view(request: HttpRequest, rechnung_id: int) -> HttpResponse:
    """Stream the invoice PDF or surface an explicit error message if WeasyPrint fails."""
    rechnung = get_object_or_404(
        Rechnung.objects.select_related("projekt", "projekt__standort", "kunde", "buchungskonto"),
        pk=rechnung_id,
    )
    if not kann_projekt_sehen(request.user, rechnung.projekt):
        raise PermissionDenied("Kein Zugriff auf diese Rechnung.")

    try:
        pdf_bytes = services.generiere_rechnung_pdf(request.user, rechnung)
    except RuntimeError as exc:
        messages.error(request, str(exc))
        return HttpResponse(services.render_rechnung_pdf_html(rechnung))

    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    filename = rechnung.rechnungsnummer or f"Rechnungsentwurf-{rechnung.pk}"
    response["Content-Disposition"] = f'inline; filename="{filename}.pdf"'
    return response


@require_permission(kann_rechnung_sehen)
def rechnung_xml_view(request: HttpRequest, rechnung_id: int) -> HttpResponse:
    """Download an XRechnung CII XML file for a booked invoice."""
    rechnung = get_object_or_404(
        Rechnung.objects.select_related("projekt", "projekt__standort", "kunde", "buchungskonto"),
        pk=rechnung_id,
    )
    if not kann_projekt_sehen(request.user, rechnung.projekt):
        raise PermissionDenied("Kein Zugriff auf diese Rechnung.")
    try:
        xml_str = services.generiere_xrechnung_xml(rechnung)
        services.validiere_xrechnung_xml(xml_str)
    except ValidationError as exc:
        messages.error(request, str(exc))
        return redirect("billing:rechnung_detail", rechnung_id=rechnung.id)

    response = HttpResponse(xml_str, content_type="application/xml; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{rechnung.rechnungsnummer}.xml"'
    return response


@require_permission(kann_buchhaltung)
def datev_export_view(request: HttpRequest) -> HttpResponse:
    """Export all booked/locked Standort-scoped invoices as a DATEV CSV batch."""
    projekte = hole_sichtbare_projekte(request.user)
    rechnungen = list(
        Rechnung.objects.select_related("projekt", "kunde", "buchungskonto")
        .prefetch_related("positionen")
        .filter(
            projekt__in=projekte,
            status__in=[RechnungStatus.BOOKED, RechnungStatus.LOCKED],
        )
    )
    csv_data = services.generiere_datev_csv(request.user, rechnungen)
    response = HttpResponse(csv_data, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="datev_buchungsstapel.csv"'
    return response
