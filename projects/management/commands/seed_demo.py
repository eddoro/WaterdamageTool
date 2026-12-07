"""Management command seeding idempotent local demo records across all Pluvius apps."""

import os
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Abteilung, Benutzer, ExterneRolle, Mitarbeiter, Rolle, Standort
from billing import services as billing_services
from billing.models import Angebot, Arbeitsnachweis, Buchungskonto, Rechnung
from inventory import services as inv_services
from inventory.models import Geraet, GeraetKategorie, Material
from projects.models import (
    Auftrag,
    Bericht,
    Dokument,
    DokumentTyp,
    Kunde,
    Projekt,
    ProjektStatus,
    ProjektZuweisung,
    Termin,
)


def _erstelle_benutzer(
    *,
    username: str,
    password: str,
    rolle: str,
    standort: Standort | None,
    is_superuser: bool = False,
    is_staff: bool = False,
    can_quote: bool = False,
    can_invoice: bool = False,
    can_accounting: bool = False,
    can_archive: bool = False,
    can_view_external_docs: bool = False,
    externe_rolle: str = "",
) -> Benutzer:
    """Get or create a demo user account and ensure its password and role flags are set."""
    user, created = Benutzer.objects.get_or_create(
        username=username,
        defaults={
            "rolle": rolle,
            "standort": standort,
            "is_superuser": is_superuser,
            "is_staff": is_staff,
            "can_quote": can_quote,
            "can_invoice": can_invoice,
            "can_accounting": can_accounting,
            "can_archive": can_archive,
            "can_view_external_docs": can_view_external_docs,
            "externe_rolle": externe_rolle,
        },
    )
    if created:
        user.set_password(password)
        user.save()
    return user


@transaction.atomic
def seed_demo_daten(password: str) -> dict[str, Any]:
    """Populate idempotent sample Standorte, users, projects, inventory, and billing data."""
    ber, _ = Standort.objects.get_or_create(
        code="BER",
        defaults={
            "name": "Standort Berlin",
            "adresse": "Musterstraße 1\n10115 Berlin",
            "telefon": "+49 30 1234560",
            "email": "berlin@pluvius.local",
        },
    )
    muc, _ = Standort.objects.get_or_create(
        code="MUC",
        defaults={
            "name": "Standort München",
            "adresse": "Beispielweg 5\n80331 München",
            "telefon": "+49 89 9876540",
            "email": "muenchen@pluvius.local",
        },
    )

    admin_user = _erstelle_benutzer(
        username="admin",
        password=password,
        rolle=Rolle.MANAGEMENT,
        standort=ber,
        is_superuser=True,
        is_staff=True,
        can_quote=True,
        can_invoice=True,
        can_accounting=True,
        can_archive=True,
    )
    innendienst = _erstelle_benutzer(
        username="innendienst",
        password=password,
        rolle=Rolle.INNENDIENST,
        standort=ber,
        can_quote=True,
        can_invoice=True,
        can_accounting=True,
        can_archive=True,
    )
    _erstelle_benutzer(
        username="bauleitung",
        password=password,
        rolle=Rolle.BAULEITUNG,
        standort=ber,
        can_quote=True,
    )
    aussendienst = _erstelle_benutzer(
        username="aussendienst",
        password=password,
        rolle=Rolle.AUSSENDIENST,
        standort=ber,
    )
    extern_hv = _erstelle_benutzer(
        username="extern_hv",
        password=password,
        rolle=Rolle.EXTERN,
        standort=None,
        externe_rolle=ExterneRolle.PROPERTY_MANAGER,
        can_view_external_docs=True,
    )

    ma_trocknung, _ = Mitarbeiter.objects.get_or_create(
        personalnummer="MA-001",
        defaults={
            "vorname": "Max",
            "nachname": "Mustermann",
            "standort": ber,
            "abteilung": Abteilung.TROCKNUNG,
            "benutzer": aussendienst,
            "telefon": "+49 170 1112233",
        },
    )
    ma_leck, _ = Mitarbeiter.objects.get_or_create(
        personalnummer="MA-002",
        defaults={
            "vorname": "Lena",
            "nachname": "Weber",
            "standort": ber,
            "abteilung": Abteilung.LECKORTUNG,
            "telefon": "+49 170 4445566",
        },
    )

    kunde_ber, _ = Kunde.objects.get_or_create(
        kundennummer="K-1001",
        defaults={
            "name": "Hausverwaltung Spree GmbH",
            "standort": ber,
            "adresse": "Unter den Linden 10\n10117 Berlin",
            "email": "schaden@spree-hv.local",
            "zahlungsziel_tage": 14,
            "skonto_prozent": Decimal("2.00"),
            "skonto_tage": 7,
        },
    )
    kunde_muc, _ = Kunde.objects.get_or_create(
        kundennummer="K-2001",
        defaults={
            "name": "Isar Immobilien AG",
            "standort": muc,
            "adresse": "Leopoldstraße 44\n80802 München",
            "email": "objekte@isar-ag.local",
            "zahlungsziel_tage": 30,
        },
    )

    prj_ber, _ = Projekt.objects.get_or_create(
        projektnummer="PRJ-2026-0001",
        defaults={
            "titel": "Leitungswasserschaden EG",
            "standort": ber,
            "kunde": kunde_ber,
            "schadenadresse": "Berliner Allee 22, 13088 Berlin",
            "gebaeude_info": "Mehrfamilienhaus, Baujahr 1978, Estrichdämmung",
            "mieter_info": "Familie Becker (EG links)",
            "versicherung_info": "Allianz Wohngebäudeversicherung",
            "schadennummer": "VS-2026-88412",
            "status": ProjektStatus.LAUFEND,
        },
    )
    prj_muc, _ = Projekt.objects.get_or_create(
        projektnummer="PRJ-2026-0002",
        defaults={
            "titel": "Kellerüberflutung nach Starkregen",
            "standort": muc,
            "kunde": kunde_muc,
            "schadenadresse": "Sendlinger Str. 18, 80331 München",
            "status": ProjektStatus.NEU,
        },
    )

    ProjektZuweisung.objects.get_or_create(
        projekt=prj_ber,
        benutzer=extern_hv,
        defaults={"rolle": ExterneRolle.PROPERTY_MANAGER},
    )

    auf_leck, _ = Auftrag.objects.get_or_create(
        auftragsnummer="AUF-2026-0001",
        defaults={
            "projekt": prj_ber,
            "abteilung": Abteilung.LECKORTUNG,
            "titel": "Thermografie & Druckprüfung",
            "beschreibung": "Ortung der Leckage im Steigstrang Küche/Bad.",
            "bauleiter": ma_leck,
        },
    )
    auf_trock, _ = Auftrag.objects.get_or_create(
        auftragsnummer="AUF-2026-0002",
        defaults={
            "projekt": prj_ber,
            "abteilung": Abteilung.TROCKNUNG,
            "titel": "Technische Dämmschichttrocknung",
            "beschreibung": "Aufbau Kondenstrockner und Seitenkanalverdichter.",
            "bauleiter": ma_trocknung,
        },
    )
    Auftrag.objects.get_or_create(
        auftragsnummer="AUF-2026-0003",
        defaults={
            "projekt": prj_muc,
            "abteilung": Abteilung.SANIERUNG,
            "titel": "Putz- und Malerarbeiten Keller",
        },
    )

    now = timezone.now().replace(minute=0, second=0, microsecond=0)
    Termin.objects.get_or_create(
        auftrag=auf_trock,
        titel="Erstaufbau Trocknungsgeräte",
        defaults={
            "start_zeit": now + timedelta(days=1),
            "end_zeit": now + timedelta(days=1, hours=2),
            "mitarbeiter": ma_trocknung,
            "notizen": "Zugang über Hausmeisterbüro.",
        },
    )
    Bericht.objects.get_or_create(
        auftrag=auf_trock,
        titel="Erstmessung Wohnzimmer & Flur",
        defaults={
            "autor": aussendienst,
            "inhalt": "Estrich und Wandanschluss deutlich durchfeuchtet.",
            "feuchtigkeitsmessung": "Estrich 92 Digits, Wand 78 Digits",
        },
    )
    Dokument.objects.get_or_create(
        auftrag=auf_trock,
        titel="Schadenfoto Wohnzimmer (für Hausverwaltung)",
        defaults={
            "typ": DokumentTyp.FOTO,
            "extern_sichtbar": True,
            "hochgeladen_von": admin_user,
        },
    )
    Dokument.objects.get_or_create(
        auftrag=auf_trock,
        titel="Internes Kalkulationsprotokoll",
        defaults={
            "typ": DokumentTyp.BERICHT,
            "extern_sichtbar": False,
            "hochgeladen_von": innendienst,
        },
    )

    g1, g1_created = Geraet.objects.get_or_create(
        seriennummer="SN-9001",
        defaults={
            "bezeichnung": "Trotec TTK 170 S",
            "kategorie": GeraetKategorie.ENTFEUCHTER,
            "standort": ber,
        },
    )
    Geraet.objects.get_or_create(
        seriennummer="SN-9002",
        defaults={
            "bezeichnung": "Seitenkanalverdichter VX-4",
            "kategorie": GeraetKategorie.GEBLAESE,
            "standort": ber,
        },
    )
    Geraet.objects.get_or_create(
        seriennummer="SN-9003",
        defaults={
            "bezeichnung": "Gann Hydromette BL H 40",
            "kategorie": GeraetKategorie.MESSGERAET,
            "standort": ber,
        },
    )
    if g1_created:
        inv_services.geraet_aufstellen(aussendienst, g1, auf_trock, notiz="Wohnzimmer Ecke")

    mat, mat_created = Material.objects.get_or_create(
        artikelnummer="MAT-10",
        defaults={
            "bezeichnung": "PE-Schutzfolie 4m",
            "einheit": "m",
            "standort": ber,
            "bestand": Decimal("50.00"),
            "einzelpreis": Decimal("2.50"),
        },
    )
    Material.objects.get_or_create(
        artikelnummer="MAT-20",
        defaults={
            "bezeichnung": "Schimmel-Desinfektionsmittel",
            "einheit": "L",
            "standort": ber,
            "bestand": Decimal("15.00"),
            "einzelpreis": Decimal("18.90"),
        },
    )
    if mat_created:
        inv_services.material_verbrauchen(aussendienst, mat, auf_trock, menge=Decimal("8.00"))

    konto_19, _ = Buchungskonto.objects.get_or_create(
        kontonummer="8400",
        defaults={"bezeichnung": "Erlöse 19% USt", "steuersatz": Decimal("19.00")},
    )
    Buchungskonto.objects.get_or_create(
        kontonummer="8300",
        defaults={"bezeichnung": "Erlöse 7% USt", "steuersatz": Decimal("7.00")},
    )
    Buchungskonto.objects.get_or_create(
        kontonummer="8337",
        defaults={
            "bezeichnung": "Erlöse § 13b UStG",
            "steuersatz": Decimal("0.00"),
            "steuer_hinweis": "Steuerschuldnerschaft des Leistungsempfängers nach § 13b UStG.",
        },
    )

    if not Angebot.objects.filter(projekt=prj_ber).exists():
        angebot = billing_services.angebot_erstellen(innendienst, prj_ber, auftrag=auf_trock)
        billing_services.angebot_position_hinzufuegen(
            innendienst,
            angebot,
            beschreibung="Gerätemiete Kondenstrockner",
            menge=Decimal("14.00"),
            einheit="Tage",
            einzelpreis=Decimal("24.50"),
        )

    if not Arbeitsnachweis.objects.filter(auftrag=auf_leck).exists():
        billing_services.arbeitsnachweis_erstellen(
            aussendienst,
            auf_leck,
            mitarbeiter=ma_leck,
            datum=date.today(),
            stunden=Decimal("3.50"),
            beschreibung="Leckageortung Steigstrang durchgeführt.",
        )

    if not Rechnung.objects.filter(projekt=prj_ber).exists():
        booked = billing_services.rechnung_erstellen(
            innendienst,
            prj_ber,
            auftrag=auf_leck,
            buchungskonto=konto_19,
        )
        billing_services.rechnung_position_hinzufuegen(
            innendienst,
            booked,
            beschreibung="Leckortung inkl. Messprotokoll",
            menge=Decimal("1.00"),
            einheit="Psch",
            einzelpreis=Decimal("480.00"),
        )
        billing_services.rechnung_buchen(
            innendienst,
            booked,
            rechnungsdatum=date.today() - timedelta(days=20),
        )

        draft = billing_services.rechnung_erstellen(
            innendienst,
            prj_ber,
            auftrag=auf_trock,
            buchungskonto=konto_19,
        )
        billing_services.rechnung_position_hinzufuegen(
            innendienst,
            draft,
            beschreibung="Zwischenabrechnung Trocknungsbetrieb",
            menge=Decimal("7.00"),
            einheit="Tage",
            einzelpreis=Decimal("32.00"),
        )

    return {
        "projekte": Projekt.objects.count(),
        "auftraege": Auftrag.objects.count(),
        "rechnungen": Rechnung.objects.count(),
    }


class Command(BaseCommand):
    """Django management command wrapper invoking idempotent demo data seeding."""

    help = "Erstellt idempotente Beispieldatensätze für lokale Entwicklung und Tests."

    def add_arguments(self, parser: Any) -> None:
        """Register optional --password CLI flag for seeded demo accounts."""
        parser.add_argument(
            "--password",
            default=os.environ.get("PLUVIUS_DEMO_PASSWORD", "pluvius-demo-123"),
            help="Passwort für neu angelegte Demo-Benutzer.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        """Execute demo seeding and print summary plus created demo usernames."""
        stats = seed_demo_daten(password=options["password"])
        self.stdout.write(
            self.style.SUCCESS(
                f"Demo-Daten bereit: {stats['projekte']} Projekte, "
                f"{stats['auftraege']} Aufträge, {stats['rechnungen']} Rechnungen."
            )
        )
        self.stdout.write("Demo-Benutzer: admin, innendienst, bauleitung, aussendienst, extern_hv")
