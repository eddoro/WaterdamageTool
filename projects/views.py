"""Server-rendered and HTMX fragment views for projects, jobs, and field records."""

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from accounts.models import Rolle
from accounts.permissions import (
    hat_mindestrolle,
    ist_extern,
    kann_dokument_sehen,
    kann_preise_sehen,
    kann_projekt_bearbeiten,
    kann_projekt_sehen,
)
from billing.models import Rechnung
from inventory.models import Geraet, GeraetStatus, Material
from projects import services
from projects.forms import AuftragForm, BerichtForm, DokumentForm, ProjektForm, TerminForm
from projects.models import Auftrag, Dokument, Kunde, Projekt


@login_required
def dashboard_view(request: HttpRequest) -> HttpResponse:
    """Render the main operational dashboard with Standort-scoped project and device metrics."""
    projekte = services.hole_sichtbare_projekte(request.user)
    offene_auftraege = Auftrag.objects.filter(projekt__in=projekte).exclude(status="ABGESCHLOSSEN")
    geraete_eingesetzt = Geraet.objects.filter(status=GeraetStatus.EINGESETZT)
    if request.user.standort_id:
        geraete_eingesetzt = geraete_eingesetzt.filter(standort_id=request.user.standort_id)

    rechnungen_count = 0
    if not ist_extern(request.user) and request.user.rolle != Rolle.AUSSENDIENST:
        rechnungen_count = Rechnung.objects.filter(projekt__in=projekte).count()

    return render(
        request,
        "projects/dashboard.html",
        {
            "projekte_count": projekte.count(),
            "offene_auftraege_count": offene_auftraege.count(),
            "geraete_eingesetzt_count": geraete_eingesetzt.count(),
            "rechnungen_count": rechnungen_count,
            "letzte_projekte": projekte[:5],
        },
    )


@login_required
def projekt_liste_view(request: HttpRequest) -> HttpResponse:
    """List visible projects and handle creation of new projects via full or HTMX requests."""
    projekte = services.hole_sichtbare_projekte(request.user)
    suche = request.GET.get("q", "").strip()
    if suche:
        projekte = projekte.filter(titel__icontains=suche) | projekte.filter(
            projektnummer__icontains=suche
        )

    kunden = Kunde.objects.all()
    if request.user.standort_id:
        kunden = kunden.filter(standort_id=request.user.standort_id)

    form = ProjektForm(request.POST or None)
    form.fields["kunde"].queryset = kunden

    if request.method == "POST":
        if not hat_mindestrolle(request.user, Rolle.BAULEITUNG):
            raise PermissionDenied("Keine Berechtigung zum Anlegen von Projekten.")
        if form.is_valid():
            projekt = services.projekt_erstellen(
                request.user,
                kunde=form.cleaned_data["kunde"],
                titel=form.cleaned_data["titel"],
                schadenadresse=form.cleaned_data["schadenadresse"],
                gebaeude_info=form.cleaned_data["gebaeude_info"],
                mieter_info=form.cleaned_data["mieter_info"],
                versicherung_info=form.cleaned_data["versicherung_info"],
                schadennummer=form.cleaned_data["schadennummer"],
            )
            if request.htmx:
                projekte = services.hole_sichtbare_projekte(request.user)
                return render(
                    request,
                    "projects/partials/projekt_tabelle.html",
                    {"projekte": projekte},
                )
            return redirect("projects:projekt_detail", projekt_id=projekt.id)

    template = (
        "projects/partials/projekt_tabelle.html"
        if request.htmx and request.method == "GET"
        else "projects/projekt_liste.html"
    )
    return render(
        request,
        template,
        {
            "projekte": projekte,
            "form": form,
            "suche": suche,
            "kann_anlegen": hat_mindestrolle(request.user, Rolle.BAULEITUNG),
        },
    )


@login_required
def projekt_detail_view(request: HttpRequest, projekt_id: int) -> HttpResponse:
    """Display a single project with its Aufträge and conditionally authorized billing summary."""
    projekt = get_object_or_404(
        Projekt.objects.select_related("standort", "kunde"),
        pk=projekt_id,
    )
    if not kann_projekt_sehen(request.user, projekt):
        raise PermissionDenied("Kein Zugriff auf dieses Projekt.")

    auftraege = projekt.auftraege.select_related("bauleiter").all()
    auftrag_form = AuftragForm()
    return render(
        request,
        "projects/projekt_detail.html",
        {
            "projekt": projekt,
            "auftraege": auftraege,
            "auftrag_form": auftrag_form,
            "kann_bearbeiten": kann_projekt_bearbeiten(request.user, projekt),
            "kann_preise": kann_preise_sehen(request.user),
        },
    )


@login_required
def auftrag_erstellen_view(request: HttpRequest, projekt_id: int) -> HttpResponse:
    """HTMX/POST endpoint creating a new department job (Auftrag) within a project."""
    if request.method != "POST":
        return HttpResponse(status=405)
    projekt = get_object_or_404(Projekt, pk=projekt_id)
    if not kann_projekt_bearbeiten(request.user, projekt):
        raise PermissionDenied("Keine Berechtigung zum Anlegen eines Auftrags.")

    form = AuftragForm(request.POST)
    if form.is_valid():
        services.auftrag_erstellen(
            request.user,
            projekt,
            abteilung=form.cleaned_data["abteilung"],
            titel=form.cleaned_data["titel"],
            beschreibung=form.cleaned_data["beschreibung"],
            bauleiter=form.cleaned_data["bauleiter"],
        )
    auftraege = projekt.auftraege.select_related("bauleiter").all()
    if request.htmx:
        return render(
            request,
            "projects/partials/auftraege_liste.html",
            {"projekt": projekt, "auftraege": auftraege},
        )
    return redirect("projects:projekt_detail", projekt_id=projekt.id)


@login_required
def auftrag_detail_view(request: HttpRequest, auftrag_id: int) -> HttpResponse:
    """Display an Auftrag with its appointments, reports, documents, devices, and materials."""
    auftrag = get_object_or_404(
        Auftrag.objects.select_related(
            "projekt", "projekt__standort", "projekt__kunde", "bauleiter"
        ),
        pk=auftrag_id,
    )
    if not kann_projekt_sehen(request.user, auftrag.projekt):
        raise PermissionDenied("Kein Zugriff auf diesen Auftrag.")

    dokumente = services.hole_sichtbare_dokumente(request.user, auftrag)
    verfuegbare_geraete = Geraet.objects.filter(
        standort=auftrag.projekt.standort,
        status=GeraetStatus.VERFUEGBAR,
    )
    materialien = Material.objects.filter(standort=auftrag.projekt.standort)

    return render(
        request,
        "projects/auftrag_detail.html",
        {
            "auftrag": auftrag,
            "termine": auftrag.termine.select_related("mitarbeiter").all(),
            "berichte": auftrag.berichte.select_related("autor").all(),
            "dokumente": dokumente,
            "geraete_einsaetze": auftrag.geraete_einsaetze.select_related("geraet").all(),
            "verfuegbare_geraete": verfuegbare_geraete,
            "material_verbraeuche": auftrag.material_verbraeuche.select_related("material").all(),
            "materialien": materialien,
            "termin_form": TerminForm(),
            "bericht_form": BerichtForm(),
            "dokument_form": DokumentForm(),
            "kann_preise": kann_preise_sehen(request.user),
            "ist_extern": ist_extern(request.user),
        },
    )


@login_required
def termin_erstellen_view(request: HttpRequest, auftrag_id: int) -> HttpResponse:
    """HTMX/POST endpoint adding an appointment to an Auftrag and returning the updated list."""
    if request.method != "POST":
        return HttpResponse(status=405)
    auftrag = get_object_or_404(Auftrag.objects.select_related("projekt"), pk=auftrag_id)
    if not kann_projekt_sehen(request.user, auftrag.projekt) or ist_extern(request.user):
        raise PermissionDenied("Keine Berechtigung zum Anlegen von Terminen.")

    form = TerminForm(request.POST)
    fehler = ""
    if form.is_valid():
        try:
            services.termin_erstellen(
                request.user,
                auftrag,
                titel=form.cleaned_data["titel"],
                start_zeit=form.cleaned_data["start_zeit"],
                end_zeit=form.cleaned_data["end_zeit"],
                mitarbeiter=form.cleaned_data["mitarbeiter"],
                notizen=form.cleaned_data["notizen"],
            )
        except ValidationError as exc:
            fehler = str(exc)

    if request.htmx:
        return render(
            request,
            "projects/partials/termine_liste.html",
            {
                "auftrag": auftrag,
                "termine": auftrag.termine.select_related("mitarbeiter"),
                "fehler": fehler,
            },
        )
    return redirect("projects:auftrag_detail", auftrag_id=auftrag.id)


@login_required
def bericht_erstellen_view(request: HttpRequest, auftrag_id: int) -> HttpResponse:
    """HTMX/POST endpoint recording a site report on an Auftrag."""
    if request.method != "POST":
        return HttpResponse(status=405)
    auftrag = get_object_or_404(Auftrag.objects.select_related("projekt"), pk=auftrag_id)
    if not kann_projekt_sehen(request.user, auftrag.projekt) or ist_extern(request.user):
        raise PermissionDenied("Keine Berechtigung zum Erstellen von Berichten.")

    form = BerichtForm(request.POST)
    if form.is_valid():
        services.bericht_erstellen(
            request.user,
            auftrag,
            titel=form.cleaned_data["titel"],
            inhalt=form.cleaned_data["inhalt"],
            feuchtigkeitsmessung=form.cleaned_data["feuchtigkeitsmessung"],
        )

    if request.htmx:
        return render(
            request,
            "projects/partials/berichte_liste.html",
            {"auftrag": auftrag, "berichte": auftrag.berichte.select_related("autor")},
        )
    return redirect("projects:auftrag_detail", auftrag_id=auftrag.id)


@login_required
def dokument_hochladen_view(request: HttpRequest, auftrag_id: int) -> HttpResponse:
    """HTMX/POST endpoint attaching a photo or document to an Auftrag."""
    if request.method != "POST":
        return HttpResponse(status=405)
    auftrag = get_object_or_404(Auftrag.objects.select_related("projekt"), pk=auftrag_id)
    if not kann_projekt_sehen(request.user, auftrag.projekt) or ist_extern(request.user):
        raise PermissionDenied("Keine Berechtigung zum Hochladen von Dokumenten.")

    form = DokumentForm(request.POST, request.FILES)
    if form.is_valid():
        services.dokument_hochladen(
            request.user,
            auftrag,
            titel=form.cleaned_data["titel"],
            typ=form.cleaned_data["typ"],
            datei=form.cleaned_data.get("datei"),
            extern_sichtbar=form.cleaned_data["extern_sichtbar"],
        )

    dokumente = services.hole_sichtbare_dokumente(request.user, auftrag)
    if request.htmx:
        return render(
            request,
            "projects/partials/dokumente_liste.html",
            {"auftrag": auftrag, "dokumente": dokumente},
        )
    return redirect("projects:auftrag_detail", auftrag_id=auftrag.id)


@login_required
def dokument_detail_view(request: HttpRequest, dokument_id: int) -> HttpResponse:
    """Verify external visibility rules before serving document metadata."""
    dokument = get_object_or_404(
        Dokument.objects.select_related("auftrag", "auftrag__projekt", "hochgeladen_von"),
        pk=dokument_id,
    )
    if not kann_dokument_sehen(request.user, dokument):
        raise PermissionDenied("Kein Zugriff auf dieses Dokument.")
    return render(request, "projects/partials/dokument_detail.html", {"dokument": dokument})
