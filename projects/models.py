"""Models for customers, water-damage projects, jobs, appointments, reports, and docs."""

from decimal import Decimal

from django.conf import settings
from django.db import models

from accounts.models import Abteilung, ExterneRolle, Mitarbeiter, Standort


class Kunde(models.Model):
    """Customer record storing contact details, Standort, payment terms, and cash discount rules."""

    name = models.CharField(max_length=200)
    kundennummer = models.CharField(max_length=30, unique=True)
    standort = models.ForeignKey(Standort, on_delete=models.PROTECT, related_name="kunden")
    adresse = models.TextField(blank=True)
    email = models.EmailField(blank=True)
    telefon = models.CharField(max_length=50, blank=True)
    zahlungsziel_tage = models.PositiveIntegerField(
        default=14,
        help_text="Zahlungsziel in Tagen (Grundlage für Fälligkeit und Mahnstufe).",
    )
    skonto_prozent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    skonto_tage = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "Kunde"
        verbose_name_plural = "Kunden"
        ordering = ["name"]

    def __str__(self) -> str:
        """Return customer number and name."""
        return f"{self.kundennummer} – {self.name}"


class ProjektStatus(models.TextChoices):
    """Lifecycle states of a water-damage project."""

    NEU = "NEU", "Neu"
    LAUFEND = "LAUFEND", "Laufend"
    ABGESCHLOSSEN = "ABGESCHLOSSEN", "Abgeschlossen"
    ARCHIVIERT = "ARCHIVIERT", "Archiviert"


class Projekt(models.Model):
    """Damage case at one address linking customer, building, tenants, and Standort."""

    projektnummer = models.CharField(max_length=30, unique=True)
    titel = models.CharField(max_length=200)
    standort = models.ForeignKey(Standort, on_delete=models.PROTECT, related_name="projekte")
    kunde = models.ForeignKey(Kunde, on_delete=models.PROTECT, related_name="projekte")
    schadenadresse = models.TextField()
    gebaeude_info = models.TextField(blank=True)
    mieter_info = models.TextField(blank=True)
    versicherung_info = models.TextField(blank=True)
    schadennummer = models.CharField(max_length=80, blank=True)
    status = models.CharField(
        max_length=20,
        choices=ProjektStatus.choices,
        default=ProjektStatus.NEU,
    )
    erstellt_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Projekt"
        verbose_name_plural = "Projekte"
        ordering = ["-erstellt_am"]

    def __str__(self) -> str:
        """Return project number and title."""
        return f"{self.projektnummer} – {self.titel}"


class ProjektZuweisung(models.Model):
    """Explicit assignment granting an external user scoped access to one Projekt."""

    projekt = models.ForeignKey(Projekt, on_delete=models.CASCADE, related_name="zuweisungen")
    benutzer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="projekt_zuweisungen",
    )
    rolle = models.CharField(max_length=20, choices=ExterneRolle.choices)
    erstellt_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Projektzuweisung"
        verbose_name_plural = "Projektzuweisungen"
        unique_together = [("projekt", "benutzer")]

    def __str__(self) -> str:
        """Return project, assigned external user, and stakeholder role."""
        return (
            f"{self.projekt.projektnummer}: {self.benutzer.username} ({self.get_rolle_display()})"
        )


class AuftragStatus(models.TextChoices):
    """Workflow states for an individual department job (Auftrag)."""

    OFFEN = "OFFEN", "Offen"
    IN_ARBEIT = "IN_ARBEIT", "In Arbeit"
    ABGESCHLOSSEN = "ABGESCHLOSSEN", "Abgeschlossen"


class Auftrag(models.Model):
    """Department-owned job inside a Projekt; owns reports, photos, documents, and appointments."""

    projekt = models.ForeignKey(Projekt, on_delete=models.CASCADE, related_name="auftraege")
    auftragsnummer = models.CharField(max_length=40, unique=True)
    abteilung = models.CharField(max_length=20, choices=Abteilung.choices)
    titel = models.CharField(max_length=200)
    beschreibung = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=AuftragStatus.choices,
        default=AuftragStatus.OFFEN,
    )
    bauleiter = models.ForeignKey(
        Mitarbeiter,
        on_delete=models.SET_NULL,
        related_name="geleitete_auftraege",
        null=True,
        blank=True,
    )
    erstellt_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Auftrag"
        verbose_name_plural = "Aufträge"
        ordering = ["-erstellt_am"]

    def __str__(self) -> str:
        """Return job number, department, and title."""
        return f"{self.auftragsnummer} ({self.get_abteilung_display()}) – {self.titel}"


class Termin(models.Model):
    """Field appointment belonging to a specific Auftrag."""

    auftrag = models.ForeignKey(Auftrag, on_delete=models.CASCADE, related_name="termine")
    titel = models.CharField(max_length=200)
    start_zeit = models.DateTimeField()
    end_zeit = models.DateTimeField()
    mitarbeiter = models.ForeignKey(
        Mitarbeiter,
        on_delete=models.SET_NULL,
        related_name="termine",
        null=True,
        blank=True,
    )
    notizen = models.TextField(blank=True)

    class Meta:
        verbose_name = "Termin"
        verbose_name_plural = "Termine"
        ordering = ["start_zeit"]

    def __str__(self) -> str:
        """Return appointment title and start timestamp."""
        return f"{self.titel} ({self.start_zeit:%d.%m.%Y %H:%M})"


class Bericht(models.Model):
    """Site report or moisture measurement entry attached to an Auftrag."""

    auftrag = models.ForeignKey(Auftrag, on_delete=models.CASCADE, related_name="berichte")
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="berichte",
    )
    titel = models.CharField(max_length=200)
    inhalt = models.TextField()
    feuchtigkeitsmessung = models.TextField(blank=True)
    erstellt_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Bericht"
        verbose_name_plural = "Berichte"
        ordering = ["-erstellt_am"]

    def __str__(self) -> str:
        """Return report title and associated job number."""
        return f"{self.titel} ({self.auftrag.auftragsnummer})"


class DokumentTyp(models.TextChoices):
    """Classification of uploaded job documents and site photos."""

    FOTO = "FOTO", "Foto"
    BERICHT = "BERICHT", "Bericht / Protokoll"
    SONSTIGES = "SONSTIGES", "Sonstiges"


class Dokument(models.Model):
    """Photo or file attached to an Auftrag with per-document external visibility control."""

    auftrag = models.ForeignKey(Auftrag, on_delete=models.CASCADE, related_name="dokumente")
    titel = models.CharField(max_length=200)
    typ = models.CharField(max_length=20, choices=DokumentTyp.choices, default=DokumentTyp.FOTO)
    datei = models.FileField(upload_to="auftraege/dokumente/", blank=True, null=True)
    extern_sichtbar = models.BooleanField(
        default=False,
        help_text=(
            "Muss gemeinsam mit dem Benutzerrecht gesetzt sein, damit Externe das Dokument sehen."
        ),
    )
    hochgeladen_von = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="hochgeladene_dokumente",
    )
    erstellt_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Dokument"
        verbose_name_plural = "Dokumente"
        ordering = ["-erstellt_am"]

    def __str__(self) -> str:
        """Return document title and classification."""
        return f"{self.titel} [{self.get_typ_display()}]"
