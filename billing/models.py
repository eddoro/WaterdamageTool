"""Domain models for booking accounts, quotes (Angebote), work records, and invoices."""

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from accounts.models import Mitarbeiter
from projects.models import Auftrag, Kunde, Projekt


class Buchungskonto(models.Model):
    """Accounting revenue/tax account defining the VAT rate and optional legal tax notice."""

    kontonummer = models.CharField(max_length=20, unique=True)
    bezeichnung = models.CharField(max_length=150)
    steuersatz = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        help_text="Steuersatz in Prozent (z. B. 19.00, 7.00 oder 0.00 für § 13b UStG).",
    )
    steuer_hinweis = models.CharField(
        max_length=255,
        blank=True,
        help_text="Pflichthinweis für die Rechnung (z. B. Steuerschuldnerschaft nach § 13b UStG).",
    )
    aktiv = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Buchungskonto"
        verbose_name_plural = "Buchungskonten"
        ordering = ["kontonummer"]

    def __str__(self) -> str:
        """Return account number, label, and tax rate."""
        return f"{self.kontonummer} – {self.bezeichnung} ({self.steuersatz}%)"


class AngebotStatus(models.TextChoices):
    """Lifecycle states of a customer quote (Angebot)."""

    ENTWURF = "ENTWURF", "Entwurf"
    VERSENDET = "VERSENDET", "Versendet"
    ANGENOMMEN = "ANGENOMMEN", "Angenommen"
    ABGELEHNT = "ABGELEHNT", "Abgelehnt"


class Angebot(models.Model):
    """Customer quote linked to a Projekt and optionally a specific Auftrag."""

    angebotsnummer = models.CharField(max_length=40, unique=True)
    projekt = models.ForeignKey(Projekt, on_delete=models.CASCADE, related_name="angebote")
    auftrag = models.ForeignKey(
        Auftrag,
        on_delete=models.SET_NULL,
        related_name="angebote",
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=AngebotStatus.choices,
        default=AngebotStatus.ENTWURF,
    )
    erstellt_von = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="erstellte_angebote",
    )
    erstellt_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Angebot"
        verbose_name_plural = "Angebote"
        ordering = ["-erstellt_am"]

    def __str__(self) -> str:
        """Return quote number and project title."""
        return f"{self.angebotsnummer} – {self.projekt.titel}"


class AngebotsPosition(models.Model):
    """Individual line item inside an Angebot using Decimal quantity and unit price."""

    angebot = models.ForeignKey(Angebot, on_delete=models.CASCADE, related_name="positionen")
    beschreibung = models.CharField(max_length=255)
    menge = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1.00"))
    einheit = models.CharField(max_length=20, default="Stk")
    einzelpreis = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        verbose_name = "Angebotsposition"
        verbose_name_plural = "Angebotspositionen"

    def __str__(self) -> str:
        """Return line item summary."""
        return f"{self.beschreibung} ({self.menge} {self.einheit})"


class Arbeitsnachweis(models.Model):
    """Work record documenting field labor hours on an Auftrag."""

    nachweisnummer = models.CharField(max_length=40, unique=True)
    auftrag = models.ForeignKey(
        Auftrag,
        on_delete=models.CASCADE,
        related_name="arbeitsnachweise",
    )
    mitarbeiter = models.ForeignKey(
        Mitarbeiter,
        on_delete=models.PROTECT,
        related_name="arbeitsnachweise",
    )
    datum = models.DateField()
    stunden = models.DecimalField(max_digits=6, decimal_places=2)
    beschreibung = models.TextField()
    freigegeben = models.BooleanField(default=False)
    erstellt_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Arbeitsnachweis"
        verbose_name_plural = "Arbeitsnachweise"
        ordering = ["-datum"]

    def __str__(self) -> str:
        """Return work record number and employee."""
        return f"{self.nachweisnummer} – {self.mitarbeiter}"


class RechnungStatus(models.TextChoices):
    """Immutable-after-booking invoice lifecycle states."""

    DRAFT = "DRAFT", "Entwurf"
    BOOKED = "BOOKED", "Gebucht"
    LOCKED = "LOCKED", "Gesperrt"


class RechnungTyp(models.TextChoices):
    """Document type distinguishing standard invoices from cancellations and credit notes."""

    RECHNUNG = "RECHNUNG", "Rechnung"
    STORNO = "STORNO", "Stornorechnung"
    GUTSCHRIFT = "GUTSCHRIFT", "Gutschrift"


class Rechnung(models.Model):
    """Invoice header enforcing immutability once booked or locked."""

    rechnungsnummer = models.CharField(max_length=40, unique=True, null=True, blank=True)
    projekt = models.ForeignKey(Projekt, on_delete=models.PROTECT, related_name="rechnungen")
    auftrag = models.ForeignKey(
        Auftrag,
        on_delete=models.SET_NULL,
        related_name="rechnungen",
        null=True,
        blank=True,
    )
    angebot = models.ForeignKey(
        Angebot,
        on_delete=models.SET_NULL,
        related_name="rechnungen",
        null=True,
        blank=True,
    )
    kunde = models.ForeignKey(Kunde, on_delete=models.PROTECT, related_name="rechnungen")
    buchungskonto = models.ForeignKey(
        Buchungskonto,
        on_delete=models.PROTECT,
        related_name="rechnungen",
        null=True,
        blank=True,
    )
    typ = models.CharField(
        max_length=20,
        choices=RechnungTyp.choices,
        default=RechnungTyp.RECHNUNG,
    )
    storno_fuer = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="korrekturen",
        null=True,
        blank=True,
    )
    storno_grund = models.CharField(max_length=255, blank=True)
    status = models.CharField(
        max_length=20,
        choices=RechnungStatus.choices,
        default=RechnungStatus.DRAFT,
    )
    rechnungsdatum = models.DateField(null=True, blank=True)
    faellig_am = models.DateField(null=True, blank=True)
    bezahlt = models.BooleanField(default=False)
    erstellt_von = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="erstellte_rechnungen",
    )
    erstellt_am = models.DateTimeField(auto_now_add=True)
    gebucht_am = models.DateTimeField(null=True, blank=True)
    gesperrt_am = models.DateTimeField(null=True, blank=True)

    # Internal marker set only by service transitions (BOOKED->LOCKED or marking paid).
    _allow_state_transition = False

    class Meta:
        verbose_name = "Rechnung"
        verbose_name_plural = "Rechnungen"
        ordering = ["-erstellt_am"]

    def __str__(self) -> str:
        """Return invoice number or draft label."""
        nummer = self.rechnungsnummer or f"Entwurf #{self.pk}"
        return f"{nummer} ({self.get_status_display()})"

    def save(self, *args: object, **kwargs: object) -> None:
        """Block in-place edits of booked/locked invoices except service transitions."""
        if self.pk and not self._allow_state_transition:
            previous = Rechnung.objects.filter(pk=self.pk).values("status").first()
            if previous and previous["status"] in (RechnungStatus.BOOKED, RechnungStatus.LOCKED):
                raise ValidationError(
                    "Gebuchte oder gesperrte Rechnungen dürfen nicht direkt geändert werden. "
                    "Bitte Storno oder Gutschrift verwenden."
                )
        super().save(*args, **kwargs)


class RechnungsPosition(models.Model):
    """Invoice line item whose parent invoice must remain in DRAFT state for modifications."""

    rechnung = models.ForeignKey(Rechnung, on_delete=models.CASCADE, related_name="positionen")
    beschreibung = models.CharField(max_length=255)
    menge = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1.00"))
    einheit = models.CharField(max_length=20, default="Stk")
    einzelpreis = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        verbose_name = "Rechnungsposition"
        verbose_name_plural = "Rechnungspositionen"

    def __str__(self) -> str:
        """Return line item description and quantity."""
        return f"{self.beschreibung} ({self.menge} {self.einheit})"

    def save(self, *args: object, **kwargs: object) -> None:
        """Block saving line items onto booked or locked invoices."""
        if self.rechnung_id and not self.rechnung._allow_state_transition:
            status = (
                Rechnung.objects.filter(pk=self.rechnung_id)
                .values_list("status", flat=True)
                .first()
            )
            if status in (RechnungStatus.BOOKED, RechnungStatus.LOCKED):
                raise ValidationError(
                    "Positionen einer gebuchten oder gesperrten Rechnung sind unveränderlich."
                )
        super().save(*args, **kwargs)

    def delete(self, *args: object, **kwargs: object) -> tuple[int, dict[str, int]]:
        """Block deleting line items from booked or locked invoices."""
        if self.rechnung.status in (RechnungStatus.BOOKED, RechnungStatus.LOCKED):
            raise ValidationError(
                "Positionen einer gebuchten oder gesperrten Rechnung dürfen nicht gelöscht werden."
            )
        return super().delete(*args, **kwargs)
