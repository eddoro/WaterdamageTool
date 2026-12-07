"""Business services for creating and querying water-damage projects, jobs, and field records."""

from datetime import datetime

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from accounts.models import Benutzer, Mitarbeiter, Rolle, Standort
from accounts.permissions import (
    filter_projekte_fuer_benutzer,
    hat_mindestrolle,
    ist_extern,
    kann_projekt_bearbeiten,
    kann_projekt_sehen,
)
from config.consumers import broadcast_standort_update
from projects.models import (
    Auftrag,
    Bericht,
    Dokument,
    Kunde,
    Projekt,
    ProjektStatus,
    Termin,
)


def _naechste_nummer(prefix: str, count: int) -> str:
    """Build a deterministic human-readable sequential identifier with year and zero padding."""
    year = timezone.now().year
    return f"{prefix}-{year}-{count + 1:04d}"


def hole_sichtbare_projekte(user: Benutzer) -> QuerySet[Projekt]:
    """Return a select_related Projekt queryset scoped to the requesting user's permissions."""
    base_qs = Projekt.objects.select_related("standort", "kunde").prefetch_related("auftraege")
    return filter_projekte_fuer_benutzer(base_qs, user)


@transaction.atomic
def projekt_erstellen(
    user: Benutzer,
    *,
    kunde: Kunde,
    titel: str,
    schadenadresse: str,
    standort: Standort | None = None,
    gebaeude_info: str = "",
    mieter_info: str = "",
    versicherung_info: str = "",
    schadennummer: str = "",
) -> Projekt:
    """Create a new damage project atomically after verifying Bauleitung+ rights and Standort."""
    if not hat_mindestrolle(user, Rolle.BAULEITUNG):
        raise PermissionDenied("Mindestens Bauleitung erforderlich, um Projekte anzulegen.")

    ziel_standort = standort or user.standort
    if ziel_standort is None:
        raise ValidationError("Ein Projekt muss einem Standort zugeordnet sein.")
    if user.standort_id and ziel_standort.id != user.standort_id and user.rolle != Rolle.MANAGEMENT:
        raise PermissionDenied("Projekte können nur im eigenen Standort angelegt werden.")

    projektnummer = _naechste_nummer("PRJ", Projekt.objects.count())
    projekt = Projekt.objects.create(
        projektnummer=projektnummer,
        titel=titel,
        standort=ziel_standort,
        kunde=kunde,
        schadenadresse=schadenadresse,
        gebaeude_info=gebaeude_info,
        mieter_info=mieter_info,
        versicherung_info=versicherung_info,
        schadennummer=schadennummer,
        status=ProjektStatus.LAUFEND,
    )
    broadcast_standort_update(
        ziel_standort.id,
        "projekt_erstellt",
        {"id": projekt.id, "projektnummer": projekt.projektnummer},
    )
    return projekt


@transaction.atomic
def auftrag_erstellen(
    user: Benutzer,
    projekt: Projekt,
    *,
    abteilung: str,
    titel: str,
    beschreibung: str = "",
    bauleiter: Mitarbeiter | None = None,
) -> Auftrag:
    """Create a department job (Auftrag) inside a project and notify connected Standort clients."""
    if not kann_projekt_bearbeiten(user, projekt):
        raise PermissionDenied("Keine Berechtigung zum Anlegen eines Auftrags in diesem Projekt.")

    auftragsnummer = _naechste_nummer("AUF", Auftrag.objects.count())
    auftrag = Auftrag.objects.create(
        projekt=projekt,
        auftragsnummer=auftragsnummer,
        abteilung=abteilung,
        titel=titel,
        beschreibung=beschreibung,
        bauleiter=bauleiter,
    )
    broadcast_standort_update(
        projekt.standort_id,
        "auftrag_erstellt",
        {"id": auftrag.id, "auftragsnummer": auftrag.auftragsnummer},
    )
    return auftrag


@transaction.atomic
def auftrag_status_aendern(user: Benutzer, auftrag: Auftrag, neuer_status: str) -> Auftrag:
    """Update the workflow status of an Auftrag for authorized internal project staff."""
    if not kann_projekt_sehen(user, auftrag.projekt) or ist_extern(user):
        raise PermissionDenied("Keine Berechtigung zum Ändern des Auftragsstatus.")
    auftrag.status = neuer_status
    auftrag.save(update_fields=["status"])
    return auftrag


def hole_sichtbare_dokumente(user: Benutzer, auftrag: Auftrag) -> QuerySet[Dokument]:
    """Return documents on an Auftrag filtered by external user right and per-document flag."""
    if not kann_projekt_sehen(user, auftrag.projekt):
        return Dokument.objects.none()
    qs = auftrag.dokumente.select_related("hochgeladen_von")
    if ist_extern(user):
        if not user.can_view_external_docs:
            return Dokument.objects.none()
        return qs.filter(extern_sichtbar=True)
    return qs


@transaction.atomic
def termin_erstellen(
    user: Benutzer,
    auftrag: Auftrag,
    *,
    titel: str,
    start_zeit: datetime,
    end_zeit: datetime,
    mitarbeiter: Mitarbeiter | None = None,
    notizen: str = "",
) -> Termin:
    """Schedule a field appointment on an Auftrag after validating time order and permissions."""
    if not kann_projekt_sehen(user, auftrag.projekt) or ist_extern(user):
        raise PermissionDenied("Keine Berechtigung zum Anlegen von Terminen.")
    if end_zeit <= start_zeit:
        raise ValidationError("Das Terminende muss nach dem Terminbeginn liegen.")
    return Termin.objects.create(
        auftrag=auftrag,
        titel=titel,
        start_zeit=start_zeit,
        end_zeit=end_zeit,
        mitarbeiter=mitarbeiter,
        notizen=notizen,
    )


@transaction.atomic
def bericht_erstellen(
    user: Benutzer,
    auftrag: Auftrag,
    *,
    titel: str,
    inhalt: str,
    feuchtigkeitsmessung: str = "",
) -> Bericht:
    """Record a site report or moisture log entry against an Auftrag."""
    if not kann_projekt_sehen(user, auftrag.projekt) or ist_extern(user):
        raise PermissionDenied("Keine Berechtigung zum Erstellen von Berichten.")
    return Bericht.objects.create(
        auftrag=auftrag,
        autor=user,
        titel=titel,
        inhalt=inhalt,
        feuchtigkeitsmessung=feuchtigkeitsmessung,
    )


@transaction.atomic
def dokument_hochladen(
    user: Benutzer,
    auftrag: Auftrag,
    *,
    titel: str,
    typ: str,
    datei: object = None,
    extern_sichtbar: bool = False,
) -> Dokument:
    """Attach a photo or document to an Auftrag with explicit external visibility control."""
    if not kann_projekt_sehen(user, auftrag.projekt) or ist_extern(user):
        raise PermissionDenied("Keine Berechtigung zum Hochladen von Dokumenten.")
    return Dokument.objects.create(
        auftrag=auftrag,
        titel=titel,
        typ=typ,
        datei=datei,
        extern_sichtbar=extern_sichtbar,
        hochgeladen_von=user,
    )
