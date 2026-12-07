"""Tests for HTMX fragments, device atomicity, material stock, and offline idempotency."""

import uuid
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.urls import reverse

from accounts.models import Rolle
from inventory import services as inv_services
from inventory.models import Geraet, GeraetKategorie, GeraetStatus, Material
from projects.models import Bericht, Projekt


def test_htmx_projekt_liste_with_and_without_hx_header(
    client,
    user_factory,
    projekt_berlin,
    projekt_muenchen,
) -> None:
    """Verify HTMX endpoints return partial fragments on HX-Request and full pages otherwise."""
    user = user_factory("bl_htmx", rolle=Rolle.BAULEITUNG)
    client.force_login(user)

    url = reverse("projects:projekt_liste")
    full_resp = client.get(url)
    assert full_resp.status_code == 200
    assert b"<!doctype html>" in full_resp.content
    assert projekt_berlin.projektnummer.encode() in full_resp.content
    assert projekt_muenchen.projektnummer.encode() not in full_resp.content

    htmx_resp = client.get(url, HTTP_HX_REQUEST="true")
    assert htmx_resp.status_code == 200
    assert b"<!doctype html>" not in htmx_resp.content
    assert projekt_berlin.projektnummer.encode() in htmx_resp.content


def test_htmx_termin_erstellen_fragment(
    client,
    user_factory,
    auftrag_berlin,
) -> None:
    """Verify posting an appointment via HTMX returns the updated fragment with status 200."""
    field_user = user_factory("field_termin", rolle=Rolle.AUSSENDIENST)
    client.force_login(field_user)

    url = reverse("projects:termin_erstellen", kwargs={"auftrag_id": auftrag_berlin.id})
    resp = client.post(
        url,
        data={
            "titel": "Erstmessung vor Ort",
            "start_zeit": "2026-08-01T09:00",
            "end_zeit": "2026-08-01T10:30",
        },
        HTTP_HX_REQUEST="true",
    )
    assert resp.status_code == 200
    assert b"Erstmessung vor Ort" in resp.content


def test_device_setup_takedown_and_double_assignment_guard(
    user_factory,
    standort_berlin,
    auftrag_berlin,
) -> None:
    """Verify serialized devices cannot be assigned twice before takedown."""
    user = user_factory("field_dev", rolle=Rolle.AUSSENDIENST)
    geraet = Geraet.objects.create(
        seriennummer="SN-9001",
        bezeichnung="Trotec TTK 170 S",
        kategorie=GeraetKategorie.ENTFEUCHTER,
        standort=standort_berlin,
    )
    einsatz = inv_services.geraet_aufstellen(user, geraet, auftrag_berlin, notiz="Wohnzimmer")
    geraet.refresh_from_db()
    assert geraet.status == GeraetStatus.EINGESETZT

    with pytest.raises(ValidationError):
        inv_services.geraet_aufstellen(user, geraet, auftrag_berlin)

    inv_services.geraet_abbauen(user, einsatz)
    geraet.refresh_from_db()
    assert geraet.status == GeraetStatus.VERFUEGBAR
    assert geraet.aktueller_auftrag is None


def test_material_consumption_updates_stock_atomically(
    user_factory,
    standort_berlin,
    auftrag_berlin,
) -> None:
    """Verify material deductions decrease stock and reject overdraft quantities."""
    user = user_factory("field_mat", rolle=Rolle.AUSSENDIENST)
    material = Material.objects.create(
        artikelnummer="MAT-10",
        bezeichnung="PE-Folie",
        einheit="m",
        standort=standort_berlin,
        bestand=Decimal("20.00"),
        einzelpreis=Decimal("2.50"),
    )
    inv_services.material_verbrauchen(user, material, auftrag_berlin, menge=Decimal("5.50"))
    material.refresh_from_db()
    assert material.bestand == Decimal("14.50")

    with pytest.raises(ValidationError):
        inv_services.material_verbrauchen(user, material, auftrag_berlin, menge=Decimal("50.00"))


def test_offline_csrf_and_idempotent_report_retry(
    client,
    user_factory,
    auftrag_berlin,
) -> None:
    """Verify /offline/csrf-token works and duplicate offline retries create only one Bericht."""
    field_user = user_factory("field_offline", rolle=Rolle.AUSSENDIENST)
    client.force_login(field_user)

    csrf_resp = client.get(reverse("offline:csrf_token"))
    assert csrf_resp.status_code == 200
    assert "csrfToken" in csrf_resp.json()

    key = str(uuid.uuid4())
    url = reverse("offline:offline_bericht_submit", kwargs={"auftrag_id": auftrag_berlin.id})
    payload = {
        "titel": "Offline Feuchtigkeitsprotokoll",
        "inhalt": "Wandfeuchte gemessen",
        "feuchtigkeitsmessung": "85 Digits",
    }

    first = client.post(url, data=payload, HTTP_IDEMPOTENCY_KEY=key)
    assert first.status_code == 201
    assert first.json()["status"] == "created"

    retry = client.post(url, data=payload, HTTP_IDEMPOTENCY_KEY=key)
    assert retry.status_code == 200
    assert retry.json()["status"] == "duplicate_ignored"
    assert Bericht.objects.filter(auftrag=auftrag_berlin).count() == 1


@pytest.mark.django_db
def test_seed_demo_command_is_idempotent() -> None:
    """Verify seed_demo creates expected sample records and can run twice safely."""
    call_command("seed_demo", "--password", "test-demo-pw")
    first_count = Projekt.objects.count()
    assert first_count == 2

    call_command("seed_demo", "--password", "test-demo-pw")
    assert Projekt.objects.count() == first_count
