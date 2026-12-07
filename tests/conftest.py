"""Shared pytest fixtures for Pluvius domain tests."""

from decimal import Decimal

import pytest

from accounts.models import Abteilung, Benutzer, ExterneRolle, Mitarbeiter, Rolle, Standort
from billing.models import Buchungskonto
from projects.models import Auftrag, Kunde, Projekt, ProjektZuweisung


@pytest.fixture
def standort_berlin(db: object) -> Standort:
    """Create the Berlin branch location fixture."""
    return Standort.objects.create(
        name="Standort Berlin",
        code="BER",
        adresse="Musterstraße 1, 10115 Berlin",
    )


@pytest.fixture
def standort_muenchen(db: object) -> Standort:
    """Create the Munich branch location fixture for cross-location scoping tests."""
    return Standort.objects.create(
        name="Standort München",
        code="MUC",
        adresse="Beispielweg 5, 80331 München",
    )


@pytest.fixture
def user_factory(db: object, standort_berlin: Standort):
    """Return a factory function creating Benutzer instances with explicit roles and rights."""

    def _create(
        username: str,
        *,
        rolle: str = Rolle.AUSSENDIENST,
        standort: Standort | None = standort_berlin,
        can_quote: bool = False,
        can_invoice: bool = False,
        can_accounting: bool = False,
        can_archive: bool = False,
        can_view_external_docs: bool = False,
        externe_rolle: str = "",
    ) -> Benutzer:
        """Create and persist a test Benutzer with the specified role and specialist flags."""
        return Benutzer.objects.create_user(
            username=username,
            password="test-password-123",
            rolle=rolle,
            standort=standort,
            can_quote=can_quote,
            can_invoice=can_invoice,
            can_accounting=can_accounting,
            can_archive=can_archive,
            can_view_external_docs=can_view_external_docs,
            externe_rolle=externe_rolle,
        )

    return _create


@pytest.fixture
def kunde_berlin(db: object, standort_berlin: Standort) -> Kunde:
    """Create a Berlin customer with a 14-day payment term and 2% discount."""
    return Kunde.objects.create(
        kundennummer="K-1001",
        name="Hausverwaltung Spree GmbH",
        standort=standort_berlin,
        adresse="Unter den Linden 10, 10117 Berlin",
        zahlungsziel_tage=14,
        skonto_prozent=Decimal("2.00"),
        skonto_tage=7,
    )


@pytest.fixture
def kunde_muenchen(db: object, standort_muenchen: Standort) -> Kunde:
    """Create a Munich customer for cross-Standort isolation tests."""
    return Kunde.objects.create(
        kundennummer="K-2001",
        name="Isar Immobilien AG",
        standort=standort_muenchen,
        zahlungsziel_tage=30,
    )


@pytest.fixture
def projekt_berlin(db: object, standort_berlin: Standort, kunde_berlin: Kunde) -> Projekt:
    """Create a Berlin water-damage project."""
    return Projekt.objects.create(
        projektnummer="PRJ-2026-0001",
        titel="Leitungswasserschaden EG",
        standort=standort_berlin,
        kunde=kunde_berlin,
        schadenadresse="Berliner Allee 22, 13088 Berlin",
    )


@pytest.fixture
def projekt_muenchen(db: object, standort_muenchen: Standort, kunde_muenchen: Kunde) -> Projekt:
    """Create a Munich water-damage project."""
    return Projekt.objects.create(
        projektnummer="PRJ-2026-0002",
        titel="Kellerüberflutung",
        standort=standort_muenchen,
        kunde=kunde_muenchen,
        schadenadresse="Leopoldstr. 44, 80802 München",
    )


@pytest.fixture
def auftrag_berlin(db: object, projekt_berlin: Projekt) -> Auftrag:
    """Create a drying Auftrag inside the Berlin project."""
    return Auftrag.objects.create(
        projekt=projekt_berlin,
        auftragsnummer="AUF-2026-0001",
        abteilung=Abteilung.TROCKNUNG,
        titel="Technische Bautrocknung",
    )


@pytest.fixture
def mitarbeiter_berlin(db: object, standort_berlin: Standort) -> Mitarbeiter:
    """Create a field employee without requiring a login account."""
    return Mitarbeiter.objects.create(
        vorname="Max",
        nachname="Mustermann",
        personalnummer="MA-001",
        standort=standort_berlin,
        abteilung=Abteilung.TROCKNUNG,
    )


@pytest.fixture
def konto_19(db: object) -> Buchungskonto:
    """Create a standard 19% VAT revenue account."""
    return Buchungskonto.objects.create(
        kontonummer="8400",
        bezeichnung="Erlöse 19% USt",
        steuersatz=Decimal("19.00"),
    )


@pytest.fixture
def konto_13b(db: object) -> Buchungskonto:
    """Create a 0% reverse-charge (§13b UStG) revenue account."""
    return Buchungskonto.objects.create(
        kontonummer="8337",
        bezeichnung="Erlöse § 13b UStG",
        steuersatz=Decimal("0.00"),
        steuer_hinweis="Steuerschuldnerschaft des Leistungsempfängers nach § 13b UStG.",
    )


@pytest.fixture
def zuweisung_factory(db: object):
    """Return a helper creating external ProjektZuweisung records."""

    def _assign(
        projekt: Projekt,
        benutzer: Benutzer,
        rolle: str = ExterneRolle.PROPERTY_MANAGER,
    ) -> ProjektZuweisung:
        """Assign an external user to a project under the specified stakeholder role."""
        return ProjektZuweisung.objects.create(projekt=projekt, benutzer=benutzer, rolle=rolle)

    return _assign
