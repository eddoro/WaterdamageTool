"""Tests for quotes, invoices, immutability, Storno, XML, DATEV, and PDF rendering."""

import sys
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from django.core.exceptions import ValidationError

from accounts.models import Rolle
from billing import services
from billing.models import Buchungskonto, RechnungStatus, RechnungTyp


def test_quote_to_invoice_flow_and_decimal_totals(
    user_factory,
    projekt_berlin,
    auftrag_berlin,
    konto_19: Buchungskonto,
) -> None:
    """Verify quote creation, conversion to draft invoice, and exact Decimal VAT calculation."""
    quoter = user_factory("quoter", rolle=Rolle.INNENDIENST, can_quote=True, can_invoice=True)
    angebot = services.angebot_erstellen(quoter, projekt_berlin, auftrag=auftrag_berlin)
    services.angebot_position_hinzufuegen(
        quoter,
        angebot,
        beschreibung="Kondenstrockner Miete",
        menge=Decimal("10.00"),
        einheit="Tage",
        einzelpreis=Decimal("25.50"),
    )
    assert services.berechne_angebot_netto(angebot) == Decimal("255.00")

    rechnung = services.angebot_in_rechnung_umwandeln(quoter, angebot, buchungskonto=konto_19)
    assert rechnung.status == RechnungStatus.DRAFT
    summen = services.berechne_rechnung_summen(rechnung)
    assert summen.netto == Decimal("255.00")
    assert summen.steuerbetrag == Decimal("48.45")
    assert summen.brutto == Decimal("303.45")


def test_booking_requires_account_and_locks_in_place_edits(
    user_factory,
    projekt_berlin,
    konto_13b: Buchungskonto,
) -> None:
    """Verify booking needs a Buchungskonto, applies 0% §13b tax, and enforces immutability."""
    invoicer = user_factory("invoicer", rolle=Rolle.INNENDIENST, can_invoice=True)
    rechnung = services.rechnung_erstellen(invoicer, projekt_berlin)
    services.rechnung_position_hinzufuegen(
        invoicer,
        rechnung,
        beschreibung="Sanierungsleistung §13b",
        menge=Decimal("1.00"),
        einheit="Psch",
        einzelpreis=Decimal("1000.00"),
    )

    with pytest.raises(ValidationError):
        services.rechnung_buchen(invoicer, rechnung)

    rechnung.buchungskonto = konto_13b
    rechnung.save()
    booked = services.rechnung_buchen(invoicer, rechnung, rechnungsdatum=date(2026, 5, 1))
    assert booked.status == RechnungStatus.BOOKED
    assert booked.rechnungsnummer is not None
    assert booked.faellig_am == date(2026, 5, 15)  # kunde_berlin zahlungsziel_tage = 14

    summen = services.berechne_rechnung_summen(booked)
    assert summen.steuersatz == Decimal("0.00")
    assert summen.steuerbetrag == Decimal("0.00")
    assert summen.brutto == Decimal("1000.00")

    # Direct modification of booked invoice or adding line items must fail.
    with pytest.raises(ValidationError):
        services.rechnung_position_hinzufuegen(
            invoicer,
            booked,
            beschreibung="Nachtrag",
            menge=Decimal("1.00"),
            einheit="Stk",
            einzelpreis=Decimal("50.00"),
        )

    booked.storno_grund = "Illegale Änderung"
    with pytest.raises(ValidationError):
        booked.save()

    locked = services.rechnung_sperren(invoicer, booked)
    assert locked.status == RechnungStatus.LOCKED


def test_storno_creates_negated_credit_document(
    user_factory,
    projekt_berlin,
    konto_19: Buchungskonto,
) -> None:
    """Verify booked/locked invoices are corrected via Storno/Gutschrift with negated amounts."""
    invoicer = user_factory("invoicer_storno", rolle=Rolle.INNENDIENST, can_invoice=True)
    rechnung = services.rechnung_erstellen(invoicer, projekt_berlin, buchungskonto=konto_19)
    services.rechnung_position_hinzufuegen(
        invoicer,
        rechnung,
        beschreibung="Leckortung",
        menge=Decimal("2.00"),
        einheit="Std",
        einzelpreis=Decimal("100.00"),
    )
    booked = services.rechnung_buchen(invoicer, rechnung)
    storno = services.rechnung_stornieren(
        invoicer,
        booked,
        typ=RechnungTyp.STORNO,
        grund="Falscher Empfänger",
    )
    assert storno.storno_fuer_id == booked.id
    assert storno.typ == RechnungTyp.STORNO
    assert storno.status == RechnungStatus.BOOKED
    assert services.berechne_rechnung_summen(storno).brutto == Decimal("-238.00")


def test_mahnstufe_computed_from_customer_payment_term(
    user_factory,
    projekt_berlin,
    konto_19: Buchungskonto,
) -> None:
    """Verify reminder levels 0..3 derive dynamically from Kunde.zahlungsziel_tage."""
    invoicer = user_factory("invoicer_mahnung", rolle=Rolle.INNENDIENST, can_invoice=True)
    rechnung = services.rechnung_erstellen(invoicer, projekt_berlin, buchungskonto=konto_19)
    services.rechnung_position_hinzufuegen(
        invoicer,
        rechnung,
        beschreibung="Trocknung",
        menge=Decimal("1.00"),
        einheit="Psch",
        einzelpreis=Decimal("500.00"),
    )
    rechnungsdatum = date(2026, 6, 1)
    booked = services.rechnung_buchen(invoicer, rechnung, rechnungsdatum=rechnungsdatum)
    faellig = booked.faellig_am  # 2026-06-15

    assert services.berechne_mahnstufe(booked, stichtag=faellig) == 0
    assert services.berechne_mahnstufe(booked, stichtag=faellig + timedelta(days=1)) == 1
    assert services.berechne_mahnstufe(booked, stichtag=faellig + timedelta(days=15)) == 2
    assert services.berechne_mahnstufe(booked, stichtag=faellig + timedelta(days=30)) == 3


def test_xrechnung_xml_and_datev_csv_generation(
    user_factory,
    projekt_berlin,
    konto_19: Buchungskonto,
) -> None:
    """Verify XRechnung XML validates structurally and DATEV CSV requires accounting right."""
    accountant = user_factory(
        "buchhalter",
        rolle=Rolle.INNENDIENST,
        can_invoice=True,
        can_accounting=True,
    )
    rechnung = services.rechnung_erstellen(accountant, projekt_berlin, buchungskonto=konto_19)
    services.rechnung_position_hinzufuegen(
        accountant,
        rechnung,
        beschreibung="Messung",
        menge=Decimal("1.00"),
        einheit="Stk",
        einzelpreis=Decimal("100.00"),
    )
    booked = services.rechnung_buchen(accountant, rechnung, rechnungsdatum=date(2026, 7, 1))

    xml_str = services.generiere_xrechnung_xml(booked)
    assert services.validiere_xrechnung_xml(xml_str) is True
    assert booked.rechnungsnummer in xml_str
    assert "119.00" in xml_str

    csv_data = services.generiere_datev_csv(accountant, [booked])
    assert "Umsatz;Soll/Haben;Konto;Gegenkonto" in csv_data
    assert "119,00;S;K-1001;8400" in csv_data


def test_pdf_draft_watermark_and_weasyprint_smoke(
    monkeypatch,
    user_factory,
    projekt_berlin,
    konto_19: Buchungskonto,
) -> None:
    """Verify draft PDFs display 'Rechnungsentwurf' until booked and WeasyPrint receives HTML."""
    invoicer = user_factory("pdf_user", rolle=Rolle.INNENDIENST, can_invoice=True)
    draft = services.rechnung_erstellen(invoicer, projekt_berlin, buchungskonto=konto_19)
    services.rechnung_position_hinzufuegen(
        invoicer,
        draft,
        beschreibung="Entwurfsposition",
        menge=Decimal("1.00"),
        einheit="Stk",
        einzelpreis=Decimal("200.00"),
    )

    draft_html = services.render_rechnung_pdf_html(draft)
    assert "Rechnungsentwurf" in draft_html

    booked = services.rechnung_buchen(invoicer, draft)
    booked_html = services.render_rechnung_pdf_html(booked)
    assert "Rechnungsentwurf" not in booked_html
    assert booked.rechnungsnummer in booked_html

    mock_html_cls = MagicMock()
    mock_html_cls.return_value.write_pdf.return_value = b"%PDF-1.4-mock"
    monkeypatch.setitem(sys.modules, "weasyprint", SimpleNamespace(HTML=mock_html_cls))
    pdf_bytes = services.generiere_rechnung_pdf(invoicer, booked)
    assert pdf_bytes.startswith(b"%PDF")
    mock_html_cls.assert_called_once()

    # Integration failures in PDF generation must raise visibly instead of failing silently.
    mock_html_cls.return_value.write_pdf.side_effect = OSError("missing libgobject")
    with pytest.raises(RuntimeError, match="PDF-Erzeugung fehlgeschlagen"):
        services.generiere_rechnung_pdf(invoicer, booked)
