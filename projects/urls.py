"""URL routes for dashboard, projects, jobs, appointments, reports, and documents."""

from django.urls import path

from projects import views

app_name = "projects"

urlpatterns = [
    path("dashboard/", views.dashboard_view, name="dashboard"),
    path("", views.projekt_liste_view, name="projekt_liste"),
    path("<int:projekt_id>/", views.projekt_detail_view, name="projekt_detail"),
    path("<int:projekt_id>/auftraege/neu/", views.auftrag_erstellen_view, name="auftrag_erstellen"),
    path("auftraege/<int:auftrag_id>/", views.auftrag_detail_view, name="auftrag_detail"),
    path(
        "auftraege/<int:auftrag_id>/termine/neu/",
        views.termin_erstellen_view,
        name="termin_erstellen",
    ),
    path(
        "auftraege/<int:auftrag_id>/berichte/neu/",
        views.bericht_erstellen_view,
        name="bericht_erstellen",
    ),
    path(
        "auftraege/<int:auftrag_id>/dokumente/neu/",
        views.dokument_hochladen_view,
        name="dokument_hochladen",
    ),
    path("dokumente/<int:dokument_id>/", views.dokument_detail_view, name="dokument_detail"),
]
