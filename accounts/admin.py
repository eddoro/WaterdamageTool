"""Django admin registrations for locations, custom user accounts, and employees."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from accounts.models import Benutzer, Mitarbeiter, Standort


@admin.register(Standort)
class StandortAdmin(admin.ModelAdmin):
    """Admin configuration for Standort records."""

    list_display = ("code", "name", "telefon", "email", "aktiv")
    search_fields = ("code", "name")


@admin.register(Benutzer)
class BenutzerAdmin(UserAdmin):
    """Admin configuration extending UserAdmin with Standort, Rolle, and specialist rights."""

    list_display = (
        "username",
        "email",
        "standort",
        "rolle",
        "can_quote",
        "can_invoice",
        "can_accounting",
        "can_archive",
    )
    list_filter = ("rolle", "standort", "can_quote", "can_invoice", "can_accounting", "can_archive")
    fieldsets = UserAdmin.fieldsets + (
        (
            "Pluvius Rollen & Rechte",
            {
                "fields": (
                    "standort",
                    "rolle",
                    "externe_rolle",
                    "can_quote",
                    "can_invoice",
                    "can_accounting",
                    "can_archive",
                    "can_view_external_docs",
                )
            },
        ),
    )


@admin.register(Mitarbeiter)
class MitarbeiterAdmin(admin.ModelAdmin):
    """Admin configuration for employee records."""

    list_display = ("personalnummer", "vorname", "nachname", "standort", "abteilung", "aktiv")
    list_filter = ("standort", "abteilung", "aktiv")
    search_fields = ("personalnummer", "vorname", "nachname")
