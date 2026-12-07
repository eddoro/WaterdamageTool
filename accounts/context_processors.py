"""Template context processor exposing permission booleans for UI navigation rendering."""

from django.http import HttpRequest

from accounts import permissions


def permission_flags(request: HttpRequest) -> dict[str, bool]:
    """Expose derived permission flags to templates without replacing server-side enforcement."""
    user = getattr(request, "user", None)
    return {
        "perm_preise_sehen": permissions.kann_preise_sehen(user),
        "perm_angebot_sehen": permissions.kann_angebot_sehen(user),
        "perm_angebot_bearbeiten": permissions.kann_angebot_bearbeiten(user),
        "perm_rechnung_sehen": permissions.kann_rechnung_sehen(user),
        "perm_rechnung_bearbeiten": permissions.kann_rechnung_bearbeiten(user),
        "perm_buchhaltung": permissions.kann_buchhaltung(user),
        "perm_archiv": permissions.kann_archiv_verwalten(user),
        "perm_management": permissions.kann_benutzer_verwalten(user),
        "perm_bauleitung": permissions.hat_mindestrolle(user, "BAULEITUNG"),
        "perm_ist_extern": permissions.ist_extern(user),
    }
