"""Service helpers enforcing idempotent execution of retried form submissions."""

from collections.abc import Callable
from uuid import UUID

from django.db import IntegrityError, transaction

from accounts.models import Benutzer
from offline.models import IdempotencyRecord


def fuehre_idempotent_aus[T](
    *,
    key: UUID,
    user: Benutzer,
    endpoint: str,
    action: Callable[[], T],
) -> tuple[bool, T | None]:
    """Execute action once per UUID key; return (True, result) or (False, None) on retry."""
    with transaction.atomic():
        if IdempotencyRecord.objects.filter(key=key, user=user).exists():
            return False, None
        try:
            record = IdempotencyRecord.objects.create(key=key, user=user, endpoint=endpoint)
        except IntegrityError:
            return False, None
        result = action()
        if hasattr(result, "pk"):
            record.object_id = result.pk
            record.save(update_fields=["object_id"])
        return True, result
