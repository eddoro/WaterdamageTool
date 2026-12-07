"""Django admin registrations for booking accounts, quotes, work records, and invoices."""

from django.contrib import admin

from billing.models import (
    Angebot,
    AngebotsPosition,
    Arbeitsnachweis,
    Buchungskonto,
    Rechnung,
    RechnungsPosition,
)


@admin.register(Buchungskonto)
class BuchungskontoAdmin(admin.ModelAdmin):
    """Admin configuration for tax/booking accounts."""

    list_display = ("kontonummer", "bezeichnung", "steuersatz", "aktiv")
    list_filter = ("aktiv",)


admin.site.register(Angebot)
admin.site.register(AngebotsPosition)
admin.site.register(Arbeitsnachweis)
admin.site.register(Rechnung)
admin.site.register(RechnungsPosition)
