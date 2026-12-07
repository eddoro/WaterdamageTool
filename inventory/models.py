"""Domain models for serialized equipment setup/takedown and consumable material stock."""

from decimal import Decimal

from django.conf import settings
from django.db import models

from accounts.models import Standort
from projects.models import Auftrag


class GeraetKategorie(models.TextChoices):
    """Equipment categories used in water-damage leak detection and drying."""

    ENTFEUCHTER = "ENTFEUCHTER", "Kondenstrockner / Entfeuchter"
    GEBLAESE = "GEBLAESE", "Seitenkanalverdichter / Gebläse"
    MESSGERAET = "MESSGERAET", "Feuchtigkeitsmessgerät"
    INFRAROT = "INFRAROT", "Infrarotheizung"


class GeraetStatus(models.TextChoices):
    """Availability status of a serialized device."""

    VERFUEGBAR = "VERFUEGBAR", "Verfügbar"
    EINGESETZT = "EINGESETZT", "Eingesetzt"
    WARTUNG = "WARTUNG", "In Wartung"


class Geraet(models.Model):
    """Serialized restoration device assigned to a Standort and deployed to Aufträge."""

    seriennummer = models.CharField(max_length=80, unique=True)
    bezeichnung = models.CharField(max_length=200)
    kategorie = models.CharField(max_length=20, choices=GeraetKategorie.choices)
    standort = models.ForeignKey(Standort, on_delete=models.PROTECT, related_name="geraete")
    status = models.CharField(
        max_length=20,
        choices=GeraetStatus.choices,
        default=GeraetStatus.VERFUEGBAR,
    )
    aktueller_auftrag = models.ForeignKey(
        Auftrag,
        on_delete=models.SET_NULL,
        related_name="aktive_geraete",
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = "Gerät"
        verbose_name_plural = "Geräte"
        ordering = ["seriennummer"]

    def __str__(self) -> str:
        """Return device serial number and description."""
        return f"{self.seriennummer} – {self.bezeichnung}"


class GeraeteEinsatz(models.Model):
    """Audit trail of when a serialized device was set up on and taken down from an Auftrag."""

    geraet = models.ForeignKey(Geraet, on_delete=models.PROTECT, related_name="einsaetze")
    auftrag = models.ForeignKey(Auftrag, on_delete=models.CASCADE, related_name="geraete_einsaetze")
    aufgestellt_am = models.DateTimeField(auto_now_add=True)
    abgebaut_am = models.DateTimeField(null=True, blank=True)
    aufgestellt_von = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="geraete_aufstellungen",
    )
    notiz = models.CharField(max_length=255, blank=True)

    class Meta:
        verbose_name = "Geräteeinsatz"
        verbose_name_plural = "Geräteeinsätze"
        ordering = ["-aufgestellt_am"]

    def __str__(self) -> str:
        """Return device serial number and target job number."""
        return f"{self.geraet.seriennummer} @ {self.auftrag.auftragsnummer}"


class Material(models.Model):
    """Consumable stock item tracked per Standort using Decimal quantities and prices."""

    artikelnummer = models.CharField(max_length=50, unique=True)
    bezeichnung = models.CharField(max_length=200)
    einheit = models.CharField(max_length=20, default="Stk")
    standort = models.ForeignKey(Standort, on_delete=models.PROTECT, related_name="materialien")
    bestand = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    einzelpreis = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        verbose_name = "Material"
        verbose_name_plural = "Materialien"
        ordering = ["bezeichnung"]

    def __str__(self) -> str:
        """Return material SKU, name, and stock quantity."""
        return f"{self.artikelnummer} – {self.bezeichnung} ({self.bestand} {self.einheit})"


class MaterialVerbrauch(models.Model):
    """Consumption record linking used material quantity to a specific Auftrag."""

    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="verbraeuche")
    auftrag = models.ForeignKey(
        Auftrag,
        on_delete=models.CASCADE,
        related_name="material_verbraeuche",
    )
    menge = models.DecimalField(max_digits=10, decimal_places=2)
    erfasst_von = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="material_buchungen",
    )
    erfasst_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Materialverbrauch"
        verbose_name_plural = "Materialverbräuche"
        ordering = ["-erfasst_am"]

    def __str__(self) -> str:
        """Return material name, consumed quantity, and target job."""
        return f"{self.menge} {self.material.einheit} {self.material.bezeichnung}"
