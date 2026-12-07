"""Business services for quotes, invoices, Decimal totals, reminders, PDF, XML, and DATEV."""

import csv
import io
import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone

from accounts.models import Benutzer, Mitarbeiter
from accounts.permissions import (
    ist_extern,
    kann_angebot_bearbeiten,
    kann_buchhaltung,
    kann_projekt_sehen,
    kann_rechnung_bearbeiten,
    kann_rechnung_sehen,
)
from billing.models import (
    Angebot,
    AngebotsPosition,
    AngebotStatus,
    Arbeitsnachweis,
    Buchungskonto,
    Rechnung,
    RechnungsPosition,
    RechnungStatus,
    RechnungTyp,
)
from projects.models import Auftrag, Projekt

logger = logging.getLogger(__name__)

CENT = Decimal("0.01")
HUNDRED = Decimal("100")


@dataclass(frozen=True)
class RechnungsSummen:
    """Calculated Decimal net, tax, and gross totals for a quote or invoice."""

    netto: Decimal
    steuersatz: Decimal
    steuerbetrag: Decimal
    brutto: Decimal


def runde_betrag(betrag: Decimal) -> Decimal:
    """Round a Decimal monetary value to two decimal places using commercial half-up rounding."""
    return betrag.quantize(CENT, rounding=ROUND_HALF_UP)


def berechne_position_gesamt(menge: Decimal, einzelpreis: Decimal) -> Decimal:
    """Compute a line item's net total as Decimal without intermediate float conversion."""
    return runde_betrag(Decimal(menge) * Decimal(einzelpreis))


def berechne_rechnung_summen(rechnung: Rechnung) -> RechnungsSummen:
    """Compute net, VAT, and gross totals from line items and the booking account's tax rate."""
    positionen = rechnung.positionen.all()
    netto = runde_betrag(
        sum(
            (berechne_position_gesamt(pos.menge, pos.einzelpreis) for pos in positionen),
            Decimal("0.00"),
        )
    )
    steuersatz = (
        rechnung.buchungskonto.steuersatz if rechnung.buchungskonto is not None else Decimal("0.00")
    )
    steuerbetrag = runde_betrag((netto * steuersatz) / HUNDRED)
    brutto = runde_betrag(netto + steuerbetrag)
    return RechnungsSummen(
        netto=netto,
        steuersatz=steuersatz,
        steuerbetrag=steuerbetrag,
        brutto=brutto,
    )


def berechne_angebot_netto(angebot: Angebot) -> Decimal:
    """Calculate total net amount across all line items of a quote."""
    return runde_betrag(
        sum(
            (
                berechne_position_gesamt(pos.menge, pos.einzelpreis)
                for pos in angebot.positionen.all()
            ),
            Decimal("0.00"),
        )
    )


@transaction.atomic
def angebot_erstellen(
    user: Benutzer,
    projekt: Projekt,
    *,
    auftrag: Auftrag | None = None,
) -> Angebot:
    """Create a new customer quote after checking per-person quote permission and project access."""
    if not kann_angebot_bearbeiten(user):
        raise PermissionDenied("Recht 'Angebote' erforderlich.")
    if not kann_projekt_sehen(user, projekt):
        raise PermissionDenied("Kein Zugriff auf dieses Projekt.")

    nummer = f"ANG-{timezone.now().year}-{Angebot.objects.count() + 1:04d}"
    return Angebot.objects.create(
        angebotsnummer=nummer,
        projekt=projekt,
        auftrag=auftrag,
        erstellt_von=user,
    )


@transaction.atomic
def angebot_position_hinzufuegen(
    user: Benutzer,
    angebot: Angebot,
    *,
    beschreibung: str,
    menge: Decimal,
    einheit: str,
    einzelpreis: Decimal,
) -> AngebotsPosition:
    """Add a line item to an editable quote."""
    if not kann_angebot_bearbeiten(user):
        raise PermissionDenied("Recht 'Angebote' erforderlich.")
    return AngebotsPosition.objects.create(
        angebot=angebot,
        beschreibung=beschreibung,
        menge=menge,
        einheit=einheit,
        einzelpreis=einzelpreis,
    )


@transaction.atomic
def arbeitsnachweis_erstellen(
    user: Benutzer,
    auftrag: Auftrag,
    *,
    mitarbeiter: Mitarbeiter,
    datum: date,
    stunden: Decimal,
    beschreibung: str,
) -> Arbeitsnachweis:
    """Create a field work record (Arbeitsnachweis) on an Auftrag."""
    if not kann_projekt_sehen(user, auftrag.projekt) or ist_extern(user):
        raise PermissionDenied("Keine Berechtigung zum Erstellen eines Arbeitsnachweises.")
    if stunden <= Decimal("0"):
        raise ValidationError("Stunden müssen größer als 0 sein.")
    nummer = f"ANW-{timezone.now().year}-{Arbeitsnachweis.objects.count() + 1:04d}"
    return Arbeitsnachweis.objects.create(
        nachweisnummer=nummer,
        auftrag=auftrag,
        mitarbeiter=mitarbeiter,
        datum=datum,
        stunden=stunden,
        beschreibung=beschreibung,
    )


@transaction.atomic
def rechnung_erstellen(
    user: Benutzer,
    projekt: Projekt,
    *,
    auftrag: Auftrag | None = None,
    buchungskonto: Buchungskonto | None = None,
) -> Rechnung:
    """Create a draft invoice (Rechnungsentwurf) scoped to the project's customer."""
    if not kann_rechnung_bearbeiten(user):
        raise PermissionDenied("Recht 'Rechnungen' erforderlich.")
    if not kann_projekt_sehen(user, projekt):
        raise PermissionDenied("Kein Zugriff auf dieses Projekt.")

    return Rechnung.objects.create(
        projekt=projekt,
        auftrag=auftrag,
        kunde=projekt.kunde,
        buchungskonto=buchungskonto,
        status=RechnungStatus.DRAFT,
        typ=RechnungTyp.RECHNUNG,
        erstellt_von=user,
    )


@transaction.atomic
def angebot_in_rechnung_umwandeln(
    user: Benutzer,
    angebot: Angebot,
    *,
    buchungskonto: Buchungskonto | None = None,
) -> Rechnung:
    """Convert an accepted or existing quote into a draft invoice copying all line items."""
    if not kann_rechnung_bearbeiten(user):
        raise PermissionDenied("Recht 'Rechnungen' erforderlich.")
    if not kann_projekt_sehen(user, angebot.projekt):
        raise PermissionDenied("Kein Zugriff auf dieses Projekt.")
    if not angebot.positionen.exists():
        raise ValidationError("Ein leeres Angebot kann nicht in eine Rechnung umgewandelt werden.")

    rechnung = Rechnung.objects.create(
        projekt=angebot.projekt,
        auftrag=angebot.auftrag,
        angebot=angebot,
        kunde=angebot.projekt.kunde,
        buchungskonto=buchungskonto,
        status=RechnungStatus.DRAFT,
        typ=RechnungTyp.RECHNUNG,
        erstellt_von=user,
    )
    for pos in angebot.positionen.all():
        RechnungsPosition.objects.create(
            rechnung=rechnung,
            beschreibung=pos.beschreibung,
            menge=pos.menge,
            einheit=pos.einheit,
            einzelpreis=pos.einzelpreis,
        )
    angebot.status = AngebotStatus.ANGENOMMEN
    angebot.save(update_fields=["status"])
    return rechnung


@transaction.atomic
def rechnung_position_hinzufuegen(
    user: Benutzer,
    rechnung: Rechnung,
    *,
    beschreibung: str,
    menge: Decimal,
    einheit: str,
    einzelpreis: Decimal,
) -> RechnungsPosition:
    """Add a line item to a DRAFT invoice; rejects booked or locked invoices."""
    if not kann_rechnung_bearbeiten(user):
        raise PermissionDenied("Recht 'Rechnungen' erforderlich.")
    if rechnung.status != RechnungStatus.DRAFT:
        raise ValidationError("Positionen können nur zu Entwürfen hinzugefügt werden.")
    return RechnungsPosition.objects.create(
        rechnung=rechnung,
        beschreibung=beschreibung,
        menge=menge,
        einheit=einheit,
        einzelpreis=einzelpreis,
    )


def _naechste_rechnungsnummer(prefix: str = "RE") -> str:
    """Generate the next sequential booked invoice/credit number within an atomic transaction."""
    year = timezone.now().year
    booked_count = Rechnung.objects.exclude(rechnungsnummer__isnull=True).count()
    return f"{prefix}-{year}-{booked_count + 1:05d}"


@transaction.atomic
def rechnung_buchen(
    user: Benutzer,
    rechnung: Rechnung,
    *,
    rechnungsdatum: date | None = None,
) -> Rechnung:
    """Book a draft invoice after verifying a booking account and line items exist."""
    if not kann_rechnung_bearbeiten(user):
        raise PermissionDenied("Recht 'Rechnungen' erforderlich.")

    locked = (
        Rechnung.objects.select_for_update()
        .select_related("kunde", "buchungskonto")
        .get(pk=rechnung.pk)
    )
    if locked.status != RechnungStatus.DRAFT:
        raise ValidationError("Nur Rechnungsentwürfe können gebucht werden.")
    if locked.buchungskonto is None:
        raise ValidationError("Zum Buchen der Rechnung ist ein Buchungskonto erforderlich.")
    if not locked.positionen.exists():
        raise ValidationError("Eine Rechnung ohne Positionen kann nicht gebucht werden.")

    datum = rechnungsdatum or timezone.localdate()
    locked.rechnungsdatum = datum
    locked.faellig_am = datum + timedelta(days=locked.kunde.zahlungsziel_tage)
    prefix = "RE" if locked.typ == RechnungTyp.RECHNUNG else "ST"
    locked.rechnungsnummer = _naechste_rechnungsnummer(prefix)
    locked.status = RechnungStatus.BOOKED
    locked.gebucht_am = timezone.now()
    locked._allow_state_transition = True
    try:
        locked.save()
    finally:
        locked._allow_state_transition = False
    return locked


@transaction.atomic
def rechnung_sperren(user: Benutzer, rechnung: Rechnung) -> Rechnung:
    """Lock a booked invoice so it is marked permanently finalized for archival/export."""
    if not kann_rechnung_bearbeiten(user) and not kann_buchhaltung(user):
        raise PermissionDenied("Keine Berechtigung zum Sperren der Rechnung.")

    locked = Rechnung.objects.select_for_update().get(pk=rechnung.pk)
    if locked.status != RechnungStatus.BOOKED:
        raise ValidationError("Nur gebuchte Rechnungen können gesperrt werden.")

    locked.status = RechnungStatus.LOCKED
    locked.gesperrt_am = timezone.now()
    locked._allow_state_transition = True
    try:
        locked.save()
    finally:
        locked._allow_state_transition = False
    return locked


@transaction.atomic
def rechnung_stornieren(
    user: Benutzer,
    original: Rechnung,
    *,
    typ: str = RechnungTyp.STORNO,
    grund: str = "",
) -> Rechnung:
    """Create and book a cancellation (Storno) or credit note (Gutschrift) for a booked invoice."""
    if not kann_rechnung_bearbeiten(user):
        raise PermissionDenied("Recht 'Rechnungen' erforderlich.")
    if typ not in (RechnungTyp.STORNO, RechnungTyp.GUTSCHRIFT):
        raise ValidationError("Korrekturen müssen vom Typ STORNO oder GUTSCHRIFT sein.")

    locked_orig = (
        Rechnung.objects.select_for_update()
        .select_related("kunde", "buchungskonto", "projekt", "auftrag")
        .get(pk=original.pk)
    )
    if locked_orig.status not in (RechnungStatus.BOOKED, RechnungStatus.LOCKED):
        raise ValidationError("Nur gebuchte oder gesperrte Rechnungen können storniert werden.")
    if locked_orig.typ != RechnungTyp.RECHNUNG:
        raise ValidationError(
            "Eine Stornorechnung oder Gutschrift kann nicht erneut storniert werden."
        )

    datum = timezone.localdate()
    prefix = "ST" if typ == RechnungTyp.STORNO else "GS"
    korrektur = Rechnung.objects.create(
        rechnungsnummer=_naechste_rechnungsnummer(prefix),
        projekt=locked_orig.projekt,
        auftrag=locked_orig.auftrag,
        kunde=locked_orig.kunde,
        buchungskonto=locked_orig.buchungskonto,
        typ=typ,
        storno_fuer=locked_orig,
        storno_grund=grund,
        status=RechnungStatus.BOOKED,
        rechnungsdatum=datum,
        faellig_am=datum,
        erstellt_von=user,
        gebucht_am=timezone.now(),
    )
    korrektur._allow_state_transition = True
    try:
        for pos in locked_orig.positionen.all():
            RechnungsPosition.objects.create(
                rechnung=korrektur,
                beschreibung=f"Storno/Korrektur: {pos.beschreibung}",
                menge=pos.menge,
                einheit=pos.einheit,
                einzelpreis=-pos.einzelpreis,
            )
    finally:
        korrektur._allow_state_transition = False
    return korrektur


def berechne_mahnstufe(rechnung: Rechnung, stichtag: date | None = None) -> int:
    """Compute reminder level (0-3) dynamically from customer payment terms with no dunning job."""
    if rechnung.status not in (RechnungStatus.BOOKED, RechnungStatus.LOCKED):
        return 0
    if rechnung.typ != RechnungTyp.RECHNUNG or rechnung.bezahlt:
        return 0
    if rechnung.rechnungsdatum is None:
        return 0

    heute = stichtag or timezone.localdate()
    faellig = rechnung.faellig_am or (
        rechnung.rechnungsdatum + timedelta(days=rechnung.kunde.zahlungsziel_tage)
    )
    ueberfaellig_tage = (heute - faellig).days
    if ueberfaellig_tage <= 0:
        return 0
    if ueberfaellig_tage <= 14:
        return 1
    if ueberfaellig_tage <= 28:
        return 2
    return 3


def generiere_xrechnung_xml(rechnung: Rechnung) -> str:
    """Generate UN/CEFACT Cross-Industry Invoice (XRechnung CII) XML for a booked invoice."""
    if rechnung.status not in (RechnungStatus.BOOKED, RechnungStatus.LOCKED):
        raise ValidationError("E-Rechnung XML kann nur für gebuchte Rechnungen erzeugt werden.")

    summen = berechne_rechnung_summen(rechnung)
    ns_rsm = "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
    ns_ram = "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"
    ns_udt = "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100"

    ET.register_namespace("rsm", ns_rsm)
    ET.register_namespace("ram", ns_ram)
    ET.register_namespace("udt", ns_udt)

    root = ET.Element(f"{{{ns_rsm}}}CrossIndustryInvoice")
    ctx = ET.SubElement(root, f"{{{ns_rsm}}}ExchangedDocumentContext")
    guide = ET.SubElement(ctx, f"{{{ns_ram}}}GuidelineSpecifiedDocumentContextParameter")
    ET.SubElement(
        guide, f"{{{ns_ram}}}ID"
    ).text = "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0"

    doc = ET.SubElement(root, f"{{{ns_rsm}}}ExchangedDocument")
    ET.SubElement(doc, f"{{{ns_ram}}}ID").text = rechnung.rechnungsnummer or ""
    ET.SubElement(doc, f"{{{ns_ram}}}TypeCode").text = (
        "380" if rechnung.typ == RechnungTyp.RECHNUNG else "381"
    )
    issue = ET.SubElement(doc, f"{{{ns_ram}}}IssueDateTime")
    ET.SubElement(issue, f"{{{ns_udt}}}DateTimeString", format="102").text = (
        rechnung.rechnungsdatum.strftime("%Y%m%d") if rechnung.rechnungsdatum else ""
    )

    tx = ET.SubElement(root, f"{{{ns_rsm}}}SupplyChainTradeTransaction")
    for idx, pos in enumerate(rechnung.positionen.all(), start=1):
        line = ET.SubElement(tx, f"{{{ns_ram}}}IncludedSupplyChainTradeLineItem")
        assoc = ET.SubElement(line, f"{{{ns_ram}}}AssociatedDocumentLineDocument")
        ET.SubElement(assoc, f"{{{ns_ram}}}LineID").text = str(idx)
        prod = ET.SubElement(line, f"{{{ns_ram}}}SpecifiedTradeProduct")
        ET.SubElement(prod, f"{{{ns_ram}}}Name").text = pos.beschreibung
        settle = ET.SubElement(line, f"{{{ns_ram}}}SpecifiedLineTradeSettlement")
        line_total = ET.SubElement(
            settle, f"{{{ns_ram}}}SpecifiedTradeSettlementLineMonetarySummation"
        )
        ET.SubElement(line_total, f"{{{ns_ram}}}LineTotalAmount").text = str(
            berechne_position_gesamt(pos.menge, pos.einzelpreis)
        )

    agreement = ET.SubElement(tx, f"{{{ns_ram}}}ApplicableHeaderTradeAgreement")
    seller = ET.SubElement(agreement, f"{{{ns_ram}}}SellerTradeParty")
    ET.SubElement(seller, f"{{{ns_ram}}}Name").text = rechnung.projekt.standort.name
    buyer = ET.SubElement(agreement, f"{{{ns_ram}}}BuyerTradeParty")
    ET.SubElement(buyer, f"{{{ns_ram}}}Name").text = rechnung.kunde.name

    settlement = ET.SubElement(tx, f"{{{ns_ram}}}ApplicableHeaderTradeSettlement")
    ET.SubElement(settlement, f"{{{ns_ram}}}InvoiceCurrencyCode").text = "EUR"
    tax = ET.SubElement(settlement, f"{{{ns_ram}}}ApplicableTradeTax")
    ET.SubElement(tax, f"{{{ns_ram}}}CalculatedAmount").text = str(summen.steuerbetrag)
    ET.SubElement(tax, f"{{{ns_ram}}}TypeCode").text = "VAT"
    ET.SubElement(tax, f"{{{ns_ram}}}CategoryCode").text = (
        "AE" if summen.steuersatz == Decimal("0.00") else "S"
    )
    ET.SubElement(tax, f"{{{ns_ram}}}RateApplicablePercent").text = str(summen.steuersatz)

    monetary = ET.SubElement(
        settlement, f"{{{ns_ram}}}SpecifiedTradeSettlementHeaderMonetarySummation"
    )
    ET.SubElement(monetary, f"{{{ns_ram}}}TaxBasisTotalAmount").text = str(summen.netto)
    ET.SubElement(monetary, f"{{{ns_ram}}}TaxTotalAmount", currencyID="EUR").text = str(
        summen.steuerbetrag
    )
    ET.SubElement(monetary, f"{{{ns_ram}}}GrandTotalAmount").text = str(summen.brutto)
    ET.SubElement(monetary, f"{{{ns_ram}}}DuePayableAmount").text = str(summen.brutto)

    return ET.tostring(root, encoding="unicode", xml_declaration=True)


def validiere_xrechnung_xml(xml_content: str) -> bool:
    """Validate structural integrity and required EN16931/XRechnung nodes of generated XML."""
    root = ET.fromstring(xml_content)
    required_suffixes = (
        "ExchangedDocumentContext",
        "ExchangedDocument",
        "SupplyChainTradeTransaction",
    )
    child_tags = {elem.tag.split("}")[-1] for elem in root}
    if not all(req in child_tags for req in required_suffixes):
        raise ValidationError("XRechnung XML enthält nicht alle Pflichtabschnitte.")
    return True


def generiere_datev_csv(user: Benutzer, rechnungen: list[Rechnung]) -> str:
    """Generate a DATEV-style semicolon-delimited booking batch CSV for accounting users."""
    if not kann_buchhaltung(user):
        raise PermissionDenied("Recht 'Buchhaltung/DATEV' erforderlich.")

    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\n")
    writer.writerow(
        [
            "Umsatz",
            "Soll/Haben",
            "Konto",
            "Gegenkonto",
            "Belegdatum",
            "Belegfeld 1",
            "Buchungstext",
            "Steuersatz",
        ]
    )
    for rechnung in rechnungen:
        if rechnung.status not in (RechnungStatus.BOOKED, RechnungStatus.LOCKED):
            raise ValidationError(
                f"Rechnung {rechnung.pk} ist nicht gebucht und nicht exportierbar."
            )
        if rechnung.buchungskonto is None:
            raise ValidationError(f"Rechnung {rechnung.pk} hat kein Buchungskonto.")
        summen = berechne_rechnung_summen(rechnung)
        soll_haben = "S" if summen.brutto >= Decimal("0.00") else "H"
        writer.writerow(
            [
                f"{abs(summen.brutto):.2f}".replace(".", ","),
                soll_haben,
                rechnung.kunde.kundennummer,
                rechnung.buchungskonto.kontonummer,
                rechnung.rechnungsdatum.strftime("%d%m") if rechnung.rechnungsdatum else "",
                rechnung.rechnungsnummer or "",
                f"{rechnung.projekt.projektnummer} {rechnung.kunde.name}",
                f"{summen.steuersatz:.2f}".replace(".", ","),
            ]
        )
    return buffer.getvalue()


def render_rechnung_pdf_html(rechnung: Rechnung) -> str:
    """Render the HTML source used for WeasyPrint invoice PDFs including draft watermark."""
    summen = berechne_rechnung_summen(rechnung)
    return render_to_string(
        "billing/pdf/rechnung.html",
        {
            "rechnung": rechnung,
            "summen": summen,
            "positionen": [
                {
                    "pos": pos,
                    "gesamt": berechne_position_gesamt(pos.menge, pos.einzelpreis),
                }
                for pos in rechnung.positionen.all()
            ],
            "ist_entwurf": rechnung.status == RechnungStatus.DRAFT,
            "standort": rechnung.projekt.standort,
        },
    )


def generiere_rechnung_pdf(user: Benutzer, rechnung: Rechnung) -> bytes:
    """Render an invoice PDF via WeasyPrint and log visibly if native PDF libraries fail."""
    if not kann_rechnung_sehen(user):
        raise PermissionDenied("Keine Berechtigung zum Anzeigen von Rechnungen.")

    html_str = render_rechnung_pdf_html(rechnung)
    try:
        from weasyprint import HTML

        return HTML(string=html_str).write_pdf()
    except Exception as exc:
        logger.exception("WeasyPrint PDF-Erzeugung für Rechnung %s fehlgeschlagen.", rechnung.pk)
        raise RuntimeError(f"PDF-Erzeugung fehlgeschlagen: {exc}") from exc
