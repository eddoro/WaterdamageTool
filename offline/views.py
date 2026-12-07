"""Views for offline CSRF token refresh and idempotent field report submission."""

from uuid import UUID

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404

from accounts.permissions import ist_extern, kann_projekt_sehen
from offline.services import fuehre_idempotent_aus
from projects.models import Auftrag
from projects.services import bericht_erstellen


@login_required
def csrf_token_view(request: HttpRequest) -> JsonResponse:
    """Return a fresh CSRF token JSON payload for authenticated queued-form retries."""
    return JsonResponse({"csrfToken": get_token(request)})


@login_required
def offline_bericht_submit_view(request: HttpRequest, auftrag_id: int) -> HttpResponse:
    """Accept an idempotent field report submission using Idempotency-Key header or form field."""
    if request.method != "POST":
        return HttpResponse(status=405)
    auftrag = get_object_or_404(Auftrag.objects.select_related("projekt"), pk=auftrag_id)
    if not kann_projekt_sehen(request.user, auftrag.projekt) or ist_extern(request.user):
        raise PermissionDenied("Keine Berechtigung für diesen Auftrag.")

    raw_key = request.headers.get("Idempotency-Key") or request.POST.get("idempotency_key", "")
    try:
        key = UUID(raw_key)
    except ValueError:
        return JsonResponse({"error": "Ungültiger oder fehlender Idempotency-Key."}, status=400)

    titel = request.POST.get("titel", "").strip()
    inhalt = request.POST.get("inhalt", "").strip()
    feuchtigkeit = request.POST.get("feuchtigkeitsmessung", "").strip()
    if not titel or not inhalt:
        return JsonResponse({"error": "Titel und Inhalt sind erforderlich."}, status=400)

    created, bericht = fuehre_idempotent_aus(
        key=key,
        user=request.user,
        endpoint=request.path,
        action=lambda: bericht_erstellen(
            request.user,
            auftrag,
            titel=titel,
            inhalt=inhalt,
            feuchtigkeitsmessung=feuchtigkeit,
        ),
    )
    if not created:
        return JsonResponse({"status": "duplicate_ignored"}, status=200)
    return JsonResponse({"status": "created", "bericht_id": bericht.id}, status=201)
