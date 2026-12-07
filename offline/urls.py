"""URL routes for offline CSRF token refresh and idempotent report submissions."""

from django.urls import path

from offline import views

app_name = "offline"

urlpatterns = [
    path("csrf-token", views.csrf_token_view, name="csrf_token"),
    path(
        "auftraege/<int:auftrag_id>/berichte/",
        views.offline_bericht_submit_view,
        name="offline_bericht_submit",
    ),
]
