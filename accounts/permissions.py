"""Centralized server-side permission matrix for roles, specialist rights, and Standort scoping."""

from collections.abc import Callable
from functools import wraps
from typing import TYPE_CHECKING, Any

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse

from accounts.models import Benutzer, Rolle

if TYPE_CHECKING:
    from projects.models import Dokument, Projekt

# Hierarchical levels for general internal roles (External is intentionally excluded).
ROLLE_HIERARCHIE: dict[str, int] = {
    Rolle.AUSSENDIENST: 1,
    Rolle.BAULEITUNG: 2,
    Rolle.INNENDIENST: 3,
    Rolle.MANAGEMENT: 4,
}


def ist_authentifiziert(user: Any) -> bool:
    """Return True only when user is logged in and active."""
    return bool(
        user and getattr(user, "is_authenticated", False) and getattr(user, "is_active", False)
    )


def ist_extern(user: Any) -> bool:
    """Return True if the user is an active external stakeholder account."""
    return ist_authentifiziert(user) and getattr(user, "rolle", None) == Rolle.EXTERN


def hat_mindestrolle(user: Any, min_rolle: str) -> bool:
    """Check whether an internal user satisfies at least the requested role level."""
    if not ist_authentifiziert(user):
        return False
    if user.is_superuser:
        return True
    user_level = ROLLE_HIERARCHIE.get(user.rolle, 0)
    required_level = ROLLE_HIERARCHIE.get(min_rolle, 999)
    return user_level >= required_level


def filter_projekte_fuer_benutzer(queryset: QuerySet["Projekt"], user: Any) -> QuerySet["Projekt"]:
    """Scope a Projekt queryset by Standort or explicit external assignment."""
    if not ist_authentifiziert(user):
        return queryset.none()
    if user.is_superuser:
        return queryset
    if ist_extern(user):
        return queryset.filter(zuweisungen__benutzer=user).distinct()
    if user.rolle == Rolle.MANAGEMENT and user.standort_id is None:
        return queryset
    if user.standort_id is None:
        return queryset.none()
    return queryset.filter(standort_id=user.standort_id)


def kann_projekt_sehen(user: Any, projekt: "Projekt") -> bool:
    """Return True if user is authorized to view the given Projekt."""
    if not ist_authentifiziert(user):
        return False
    if user.is_superuser:
        return True
    if ist_extern(user):
        return projekt.zuweisungen.filter(benutzer=user).exists()
    if user.rolle == Rolle.MANAGEMENT and user.standort_id is None:
        return True
    return user.standort_id is not None and projekt.standort_id == user.standort_id


def kann_projekt_bearbeiten(user: Any, projekt: "Projekt") -> bool:
    """Return True if user can view the project and holds at least Bauleitung role."""
    return hat_mindestrolle(user, Rolle.BAULEITUNG) and kann_projekt_sehen(user, projekt)


def kann_preise_sehen(user: Any) -> bool:
    """Return True if user may see prices; Außendienst and Extern are always blocked."""
    if not ist_authentifiziert(user):
        return False
    if user.is_superuser:
        return True
    if user.rolle in (Rolle.AUSSENDIENST, Rolle.EXTERN):
        return False
    return hat_mindestrolle(user, Rolle.BAULEITUNG)


def kann_angebot_sehen(user: Any) -> bool:
    """Return True if user can inspect quotes (Außendienst and Extern are blocked from prices)."""
    if not ist_authentifiziert(user):
        return False
    if user.is_superuser:
        return True
    if user.rolle in (Rolle.AUSSENDIENST, Rolle.EXTERN):
        return False
    return bool(user.can_quote or hat_mindestrolle(user, Rolle.INNENDIENST))


def kann_angebot_bearbeiten(user: Any) -> bool:
    """Return True only when internal non-field user holds the explicit per-person quote right."""
    if not ist_authentifiziert(user):
        return False
    if user.is_superuser:
        return True
    if user.rolle in (Rolle.AUSSENDIENST, Rolle.EXTERN):
        return False
    return bool(user.can_quote)


def kann_rechnung_sehen(user: Any) -> bool:
    """Return True if user can view invoices; Außendienst must never see invoices."""
    if not ist_authentifiziert(user):
        return False
    if user.is_superuser:
        return True
    if user.rolle in (Rolle.AUSSENDIENST, Rolle.EXTERN):
        return False
    return bool(user.can_invoice or user.can_accounting)


def kann_rechnung_bearbeiten(user: Any) -> bool:
    """Return True only when user holds the explicit invoice right and is not Außendienst/Extern."""
    if not ist_authentifiziert(user):
        return False
    if user.is_superuser:
        return True
    if user.rolle in (Rolle.AUSSENDIENST, Rolle.EXTERN):
        return False
    return bool(user.can_invoice)


def kann_buchhaltung(user: Any) -> bool:
    """Return True only when user holds the explicit accounting/DATEV specialist right."""
    if not ist_authentifiziert(user):
        return False
    if user.is_superuser:
        return True
    if user.rolle in (Rolle.AUSSENDIENST, Rolle.EXTERN):
        return False
    return bool(user.can_accounting)


def kann_archiv_verwalten(user: Any) -> bool:
    """Return True only when an internal user holds the explicit archive specialist right."""
    if not ist_authentifiziert(user):
        return False
    if user.is_superuser:
        return True
    if user.rolle in (Rolle.AUSSENDIENST, Rolle.EXTERN):
        return False
    return bool(user.can_archive)


def kann_dokument_sehen(user: Any, dokument: "Dokument") -> bool:
    """Require project access plus both user right and document flag for Extern."""
    if not kann_projekt_sehen(user, dokument.auftrag.projekt):
        return False
    if ist_extern(user):
        return bool(user.can_view_external_docs and dokument.extern_sichtbar)
    return True


def kann_benutzer_verwalten(user: Any) -> bool:
    """Return True only for Management or superuser accounts administering users/locations."""
    return hat_mindestrolle(user, Rolle.MANAGEMENT)


def require_permission(
    check_fn: Callable[[Benutzer], bool],
) -> Callable[[Callable[..., HttpResponse]], Callable[..., HttpResponse]]:
    """Decorator enforcing a server-side user permission predicate before executing a view."""

    def decorator(view_func: Callable[..., HttpResponse]) -> Callable[..., HttpResponse]:
        """Wrap view_func with login and predicate permission enforcement."""

        @wraps(view_func)
        @login_required
        def _wrapped(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
            """Verify request.user satisfies check_fn or raise HTTP 403 PermissionDenied."""
            if not check_fn(request.user):
                raise PermissionDenied("Keine Berechtigung für diese Aktion.")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator
