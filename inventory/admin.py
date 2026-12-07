"""Django admin registrations for serialized devices, deployments, and materials."""

from django.contrib import admin

from inventory.models import Geraet, GeraeteEinsatz, Material, MaterialVerbrauch


@admin.register(Geraet)
class GeraetAdmin(admin.ModelAdmin):
    """Admin configuration for serialized restoration devices."""

    list_display = ("seriennummer", "bezeichnung", "kategorie", "standort", "status")
    list_filter = ("standort", "kategorie", "status")
    search_fields = ("seriennummer", "bezeichnung")


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    """Admin configuration for consumable material stock."""

    list_display = ("artikelnummer", "bezeichnung", "standort", "bestand", "einheit", "einzelpreis")
    list_filter = ("standort",)
    search_fields = ("artikelnummer", "bezeichnung")


admin.site.register(GeraeteEinsatz)
admin.site.register(MaterialVerbrauch)
