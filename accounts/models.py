"""Domain models for locations (Standort), user accounts (Benutzer), and employees (Mitarbeiter)."""

from django.contrib.auth.models import AbstractUser
from django.db import models


class Rolle(models.TextChoices):
    """General role groups with hierarchical inheritance for internal staff plus external access."""

    AUSSENDIENST = "AUSSENDIENST", "Außendienst"
    BAULEITUNG = "BAULEITUNG", "Bauleitung"
    INNENDIENST = "INNENDIENST", "Innendienst"
    MANAGEMENT = "MANAGEMENT", "Management"
    EXTERN = "EXTERN", "Extern"


class ExterneRolle(models.TextChoices):
    """External stakeholder types eligible for project-scoped assignments."""

    PROPERTY_MANAGER = "PROPERTY_MANAGER", "Hausverwaltung"
    INSURER = "INSURER", "Versicherung"
    AGENCY = "AGENCY", "Agentur / Sachverständiger"
    SUBCONTRACTOR = "SUBCONTRACTOR", "Nachunternehmer"
    CUSTOMER = "CUSTOMER", "Kunde"


class Abteilung(models.TextChoices):
    """Operational departments that own Aufträge and employees."""

    LECKORTUNG = "LECKORTUNG", "Leckortung"
    TROCKNUNG = "TROCKNUNG", "Trocknung"
    SANIERUNG = "SANIERUNG", "Sanierung"
    VERWALTUNG = "VERWALTUNG", "Verwaltung"


class Standort(models.Model):
    """Company branch/location that scopes visibility and provides letterhead assets for PDFs."""

    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=20, unique=True)
    adresse = models.TextField(blank=True)
    telefon = models.CharField(max_length=50, blank=True)
    email = models.EmailField(blank=True)
    briefkopf = models.ImageField(
        upload_to="letterheads/",
        blank=True,
        null=True,
        help_text="A4-Hintergrundbild (JPG/PNG) für PDF-Dokumente dieses Standorts.",
    )
    aktiv = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Standort"
        verbose_name_plural = "Standorte"
        ordering = ["name"]

    def __str__(self) -> str:
        """Return a readable branch label combining code and name."""
        return f"{self.code} – {self.name}"


class Benutzer(AbstractUser):
    """Login account with Standort scoping, role hierarchy, and specialist rights."""

    standort = models.ForeignKey(
        Standort,
        on_delete=models.PROTECT,
        related_name="benutzer",
        null=True,
        blank=True,
    )
    rolle = models.CharField(
        max_length=20,
        choices=Rolle.choices,
        default=Rolle.AUSSENDIENST,
    )
    externe_rolle = models.CharField(
        max_length=20,
        choices=ExterneRolle.choices,
        blank=True,
    )

    # Specialist rights: granted individually per person, never inherited by role hierarchy.
    can_quote = models.BooleanField(default=False, verbose_name="Recht: Angebote")
    can_invoice = models.BooleanField(default=False, verbose_name="Recht: Rechnungen")
    can_accounting = models.BooleanField(default=False, verbose_name="Recht: Buchhaltung/DATEV")
    can_archive = models.BooleanField(default=False, verbose_name="Recht: Archiv")
    can_view_external_docs = models.BooleanField(
        default=False,
        verbose_name="Recht: Externe Dokumente einsehen",
    )

    class Meta:
        verbose_name = "Benutzer"
        verbose_name_plural = "Benutzer"

    def __str__(self) -> str:
        """Return username and assigned role for display in admin and UI."""
        return f"{self.username} ({self.get_rolle_display()})"


class Mitarbeiter(models.Model):
    """Employee record representing field or office staff, optionally without a login account."""

    vorname = models.CharField(max_length=100)
    nachname = models.CharField(max_length=100)
    personalnummer = models.CharField(max_length=30, unique=True)
    standort = models.ForeignKey(
        Standort,
        on_delete=models.PROTECT,
        related_name="mitarbeiter",
    )
    abteilung = models.CharField(
        max_length=20,
        choices=Abteilung.choices,
        default=Abteilung.TROCKNUNG,
    )
    benutzer = models.OneToOneField(
        Benutzer,
        on_delete=models.SET_NULL,
        related_name="mitarbeiter_profil",
        null=True,
        blank=True,
    )
    telefon = models.CharField(max_length=50, blank=True)
    aktiv = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Mitarbeiter"
        verbose_name_plural = "Mitarbeiter"
        ordering = ["nachname", "vorname"]

    def __str__(self) -> str:
        """Return full employee name and personnel number."""
        return f"{self.vorname} {self.nachname} ({self.personalnummer})"
