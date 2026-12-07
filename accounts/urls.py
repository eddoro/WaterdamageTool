"""URL routes for authentication, user profiles, and employee administration."""

from django.urls import path

from accounts import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.PluviusLoginView.as_view(), name="login"),
    path("logout/", views.PluviusLogoutView.as_view(), name="logout"),
    path("profil/", views.profil_view, name="profil"),
    path("mitarbeiter/", views.mitarbeiter_liste_view, name="mitarbeiter_liste"),
]
