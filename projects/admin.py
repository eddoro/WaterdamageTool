"""Django admin registrations for customers, projects, assignments, jobs, and field records."""

from django.contrib import admin

from projects.models import Auftrag, Bericht, Dokument, Kunde, Projekt, ProjektZuweisung, Termin


@admin.register(Kunde)
class KundeAdmin(admin.ModelAdmin):
    """Admin configuration for customer records and payment terms."""

    list_display = ("kundennummer", "name", "standort", "zahlungsziel_tage", "skonto_prozent")
    list_filter = ("standort",)
    search_fields = ("kundennummer", "name")


@admin.register(Projekt)
class ProjektAdmin(admin.ModelAdmin):
    """Admin configuration for water-damage projects."""

    list_display = ("projektnummer", "titel", "standort", "kunde", "status", "erstellt_am")
    list_filter = ("standort", "status")
    search_fields = ("projektnummer", "titel", "schadennummer")


@admin.register(ProjektZuweisung)
class ProjektZuweisungAdmin(admin.ModelAdmin):
    """Admin configuration for external stakeholder project assignments."""

    list_display = ("projekt", "benutzer", "rolle", "erstellt_am")
    list_filter = ("rolle",)


@admin.register(Auftrag)
class AuftragAdmin(admin.ModelAdmin):
    """Admin configuration for department jobs inside projects."""

    list_display = ("auftragsnummer", "titel", "projekt", "abteilung", "status")
    list_filter = ("abteilung", "status")


admin.site.register(Termin)
admin.site.register(Bericht)
admin.site.register(Dokument)
