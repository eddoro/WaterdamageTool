"""Service functions for serialized device deployment/takedown and material stock deductions."""

from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.models import Benutzer
from accounts.permissions import ist_extern, kann_projekt_sehen
from inventory.models import (
    Geraet,
    GeraeteEinsatz,
    GeraetStatus,
    Material,
    MaterialVerbrauch,
)
from projects.models import Auftrag


@transaction.atomic
def geraet_aufstellen(
    user: Benutzer,
    geraet: Geraet,
    auftrag: Auftrag,
    *,
    notiz: str = "",
) -> GeraeteEinsatz:
    """Assign an available serialized device to an Auftrag and record its setup timestamp."""
    if not kann_projekt_sehen(user, auftrag.projekt) or ist_extern(user):
        raise PermissionDenied("Keine Berechtigung zum Aufstellen von Geräten.")

    locked_geraet = Geraet.objects.select_for_update().get(pk=geraet.pk)
    if locked_geraet.standort_id != auftrag.projekt.standort_id:
        raise ValidationError("Gerät gehört zu einem anderen Standort als das Projekt.")
    if locked_geraet.status != GeraetStatus.VERFUEGBAR:
        raise ValidationError(f"Gerät {locked_geraet.seriennummer} ist derzeit nicht verfügbar.")

    locked_geraet.status = GeraetStatus.EINGESETZT
    locked_geraet.aktueller_auftrag = auftrag
    locked_geraet.save(update_fields=["status", "aktueller_auftrag"])

    return GeraeteEinsatz.objects.create(
        geraet=locked_geraet,
        auftrag=auftrag,
        aufgestellt_von=user,
        notiz=notiz,
    )


@transaction.atomic
def geraet_abbauen(user: Benutzer, einsatz: GeraeteEinsatz) -> GeraeteEinsatz:
    """Take down a deployed device from an Auftrag and return it to available stock."""
    if not kann_projekt_sehen(user, einsatz.auftrag.projekt) or ist_extern(user):
        raise PermissionDenied("Keine Berechtigung zum Abbauen von Geräten.")
    if einsatz.abgebaut_am is not None:
        raise ValidationError("Dieses Gerät wurde bereits abgebaut.")

    einsatz.abgebaut_am = timezone.now()
    einsatz.save(update_fields=["abgebaut_am"])

    geraet = Geraet.objects.select_for_update().get(pk=einsatz.geraet_id)
    geraet.status = GeraetStatus.VERFUEGBAR
    geraet.aktueller_auftrag = None
    geraet.save(update_fields=["status", "aktueller_auftrag"])
    return einsatz


@transaction.atomic
def material_verbrauchen(
    user: Benutzer,
    material: Material,
    auftrag: Auftrag,
    *,
    menge: Decimal,
) -> MaterialVerbrauch:
    """Deduct consumed material quantity from Standort stock and log it against an Auftrag."""
    if not kann_projekt_sehen(user, auftrag.projekt) or ist_extern(user):
        raise PermissionDenied("Keine Berechtigung zur Materialbuchung.")
    if menge <= Decimal("0"):
        raise ValidationError("Verbrauchte Menge muss größer als 0 sein.")

    locked_material = Material.objects.select_for_update().get(pk=material.pk)
    if locked_material.standort_id != auftrag.projekt.standort_id:
        raise ValidationError("Material gehört zu einem anderen Standort als das Projekt.")
    if locked_material.bestand < menge:
        raise ValidationError("Nicht genügend Bestand für diese Entnahme vorhanden.")

    locked_material.bestand = locked_material.bestand - menge
    locked_material.save(update_fields=["bestand"])

    return MaterialVerbrauch.objects.create(
        material=locked_material,
        auftrag=auftrag,
        menge=menge,
        erfasst_von=user,
    )
