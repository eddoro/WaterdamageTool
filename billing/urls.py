"""URL routes for quotes, invoices, PDF/XML generation, and DATEV export."""

from django.urls import path

from billing import views

app_name = "billing"

urlpatterns = [
    path("angebote/", views.angebot_liste_view, name="angebot_liste"),
    path(
        "projekte/<int:projekt_id>/angebote/neu/",
        views.angebot_erstellen_view,
        name="angebot_erstellen",
    ),
    path("angebote/<int:angebot_id>/", views.angebot_detail_view, name="angebot_detail"),
    path(
        "angebote/<int:angebot_id>/umwandeln/",
        views.angebot_zu_rechnung_view,
        name="angebot_zu_rechnung",
    ),
    path(
        "auftraege/<int:auftrag_id>/arbeitsnachweis/neu/",
        views.arbeitsnachweis_erstellen_view,
        name="arbeitsnachweis_erstellen",
    ),
    path("rechnungen/", views.rechnung_liste_view, name="rechnung_liste"),
    path(
        "projekte/<int:projekt_id>/rechnungen/neu/",
        views.rechnung_erstellen_view,
        name="rechnung_erstellen",
    ),
    path("rechnungen/<int:rechnung_id>/", views.rechnung_detail_view, name="rechnung_detail"),
    path(
        "rechnungen/<int:rechnung_id>/buchen/", views.rechnung_buchen_view, name="rechnung_buchen"
    ),
    path(
        "rechnungen/<int:rechnung_id>/sperren/",
        views.rechnung_sperren_view,
        name="rechnung_sperren",
    ),
    path(
        "rechnungen/<int:rechnung_id>/stornieren/",
        views.rechnung_stornieren_view,
        name="rechnung_stornieren",
    ),
    path("rechnungen/<int:rechnung_id>/pdf/", views.rechnung_pdf_view, name="rechnung_pdf"),
    path(
        "rechnungen/<int:rechnung_id>/xrechnung.xml", views.rechnung_xml_view, name="rechnung_xml"
    ),
    path("datev/export/", views.datev_export_view, name="datev_export"),
]
