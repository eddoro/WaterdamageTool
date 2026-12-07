"""Idempotency tracking model ensuring retried offline submissions do not duplicate records."""

from django.conf import settings
from django.db import models


class IdempotencyRecord(models.Model):
    """Stores processed client submission UUIDs so retries avoid duplicate records."""

    key = models.UUIDField(unique=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="idempotency_records",
    )
    endpoint = models.CharField(max_length=200)
    object_id = models.PositiveBigIntegerField(null=True, blank=True)
    erstellt_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Idempotenz-Eintrag"
        verbose_name_plural = "Idempotenz-Einträge"

    def __str__(self) -> str:
        """Return idempotency key and target endpoint."""
        return f"{self.key} ({self.endpoint})"
