"""Permission matrix tests covering role hierarchy, specialist rights, Standort, and Extern."""

import pytest
from django.urls import reverse

from accounts.models import ExterneRolle, Rolle
from accounts.permissions import (
    hat_mindestrolle,
    kann_angebot_bearbeiten,
    kann_archiv_verwalten,
    kann_buchhaltung,
    kann_dokument_sehen,
    kann_preise_sehen,
    kann_projekt_sehen,
    kann_rechnung_bearbeiten,
    kann_rechnung_sehen,
)
from projects.models import Dokument, DokumentTyp, Projekt


@pytest.mark.parametrize(
    ("rolle", "min_rolle", "expected"),
    [
        (Rolle.AUSSENDIENST, Rolle.AUSSENDIENST, True),
        (Rolle.AUSSENDIENST, Rolle.BAULEITUNG, False),
        (Rolle.BAULEITUNG, Rolle.AUSSENDIENST, True),
        (Rolle.BAULEITUNG, Rolle.INNENDIENST, False),
        (Rolle.INNENDIENST, Rolle.BAULEITUNG, True),
        (Rolle.MANAGEMENT, Rolle.INNENDIENST, True),
        (Rolle.EXTERN, Rolle.AUSSENDIENST, False),
    ],
)
def test_role_hierarchy_matrix(user_factory, rolle: str, min_rolle: str, expected: bool) -> None:
    """Verify general internal roles inherit upward while Extern stays outside the hierarchy."""
    user = user_factory(f"user_{rolle}_{min_rolle}", rolle=rolle)
    assert hat_mindestrolle(user, min_rolle) is expected


@pytest.mark.parametrize(
    ("rolle", "can_invoice", "can_quote", "exp_prices", "exp_invoices", "exp_quote_edit"),
    [
        # Außendienst MUST NEVER see prices or invoices even if flags are set.
        (Rolle.AUSSENDIENST, False, False, False, False, False),
        (Rolle.AUSSENDIENST, True, True, False, False, False),
        # Specialist rights are NOT inherited by Management or Innendienst.
        (Rolle.MANAGEMENT, False, False, True, False, False),
        (Rolle.INNENDIENST, False, False, True, False, False),
        (Rolle.INNENDIENST, True, False, True, True, False),
        (Rolle.BAULEITUNG, False, True, True, False, True),
        (Rolle.EXTERN, True, True, False, False, False),
    ],
)
def test_specialist_rights_and_aussendienst_restrictions(
    user_factory,
    rolle: str,
    can_invoice: bool,
    can_quote: bool,
    exp_prices: bool,
    exp_invoices: bool,
    exp_quote_edit: bool,
) -> None:
    """Verify Außendienst never sees prices/invoices and specialist rights are not inherited."""
    user = user_factory(
        f"spec_{rolle}_{can_invoice}_{can_quote}",
        rolle=rolle,
        can_invoice=can_invoice,
        can_quote=can_quote,
    )
    assert kann_preise_sehen(user) is exp_prices
    assert kann_rechnung_sehen(user) is exp_invoices
    assert kann_rechnung_bearbeiten(user) is (
        rolle not in (Rolle.AUSSENDIENST, Rolle.EXTERN) and can_invoice
    )
    assert kann_angebot_bearbeiten(user) is exp_quote_edit
    assert kann_buchhaltung(user) is False
    assert kann_archiv_verwalten(user) is False


def test_standort_scoping_blocks_other_branch(
    user_factory,
    projekt_berlin: Projekt,
    projekt_muenchen: Projekt,
) -> None:
    """Verify internal users only see projects belonging to their own Standort."""
    bauleiter_berlin = user_factory("bl_berlin", rolle=Rolle.BAULEITUNG)
    assert kann_projekt_sehen(bauleiter_berlin, projekt_berlin) is True
    assert kann_projekt_sehen(bauleiter_berlin, projekt_muenchen) is False


def test_external_user_requires_project_assignment(
    user_factory,
    zuweisung_factory,
    projekt_berlin: Projekt,
    projekt_muenchen: Projekt,
) -> None:
    """Verify external users have zero access without a ProjektZuweisung record."""
    extern = user_factory("ext_makler", rolle=Rolle.EXTERN, externe_rolle=ExterneRolle.INSURER)
    assert kann_projekt_sehen(extern, projekt_berlin) is False
    assert kann_projekt_sehen(extern, projekt_muenchen) is False

    zuweisung_factory(projekt_berlin, extern, ExterneRolle.INSURER)
    assert kann_projekt_sehen(extern, projekt_berlin) is True
    assert kann_projekt_sehen(extern, projekt_muenchen) is False


def test_external_document_visibility_requires_both_flags(
    user_factory,
    zuweisung_factory,
    projekt_berlin: Projekt,
    auftrag_berlin,
) -> None:
    """Verify external users only see documents when both user right and document flag are True."""
    uploader = user_factory("bl_upload", rolle=Rolle.BAULEITUNG)
    doc_intern = Dokument.objects.create(
        auftrag=auftrag_berlin,
        titel="Internes Protokoll",
        typ=DokumentTyp.BERICHT,
        extern_sichtbar=False,
        hochgeladen_von=uploader,
    )
    doc_extern = Dokument.objects.create(
        auftrag=auftrag_berlin,
        titel="Schadenfoto Übersicht",
        typ=DokumentTyp.FOTO,
        extern_sichtbar=True,
        hochgeladen_von=uploader,
    )

    ext_no_right = user_factory(
        "ext_no_doc",
        rolle=Rolle.EXTERN,
        can_view_external_docs=False,
    )
    ext_with_right = user_factory(
        "ext_with_doc",
        rolle=Rolle.EXTERN,
        can_view_external_docs=True,
    )
    zuweisung_factory(projekt_berlin, ext_no_right)
    zuweisung_factory(projekt_berlin, ext_with_right)

    assert kann_dokument_sehen(ext_no_right, doc_intern) is False
    assert kann_dokument_sehen(ext_no_right, doc_extern) is False
    assert kann_dokument_sehen(ext_with_right, doc_intern) is False
    assert kann_dokument_sehen(ext_with_right, doc_extern) is True


def test_aussendienst_receives_403_on_invoice_endpoints(client, user_factory) -> None:
    """Verify server views return HTTP 403 when Außendienst requests invoice or DATEV URLs."""
    field_user = user_factory("field_staff", rolle=Rolle.AUSSENDIENST, can_invoice=True)
    client.force_login(field_user)

    assert client.get(reverse("billing:rechnung_liste")).status_code == 403
    assert client.get(reverse("billing:datev_export")).status_code == 403
    assert client.get(reverse("billing:angebot_liste")).status_code == 403
