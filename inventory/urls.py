"""URL routes for inventory overview and Auftrag device/material HTMX actions."""

from django.urls import path

from inventory import views

app_name = "inventory"

urlpatterns = [
    path("", views.bestand_liste_view, name="bestand_liste"),
    path(
        "auftraege/<int:auftrag_id>/geraete/aufstellen/",
        views.geraet_aufstellen_view,
        name="geraet_aufstellen",
    ),
    path("einsaetze/<int:einsatz_id>/abbauen/", views.geraet_abbauen_view, name="geraet_abbauen"),
    path(
        "auftraege/<int:auftrag_id>/material/verbrauchen/",
        views.material_verbrauchen_view,
        name="material_verbrauchen",
    ),
]
