"""WebSocket consumer and broadcast helper for live UI updates per Standort."""

from typing import Any

from asgiref.sync import async_to_sync
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from channels.layers import get_channel_layer


class LiveUpdateConsumer(AsyncJsonWebsocketConsumer):
    """WebSocket consumer that subscribes authenticated users to their Standort update group."""

    async def connect(self) -> None:
        """Accept authenticated WebSocket connections and join the user's Standort group."""
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return

        standort_id = getattr(user, "standort_id", None) or "global"
        self.group_name = f"standort_{standort_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code: int) -> None:
        """Remove the socket from its Standort group on disconnect."""
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def domain_event(self, event: dict[str, Any]) -> None:
        """Forward a domain event payload to the connected browser client."""
        await self.send_json(event["payload"])


def broadcast_standort_update(
    standort_id: int | None, event_type: str, data: dict[str, Any]
) -> None:
    """Publish a live update message to all WebSocket clients listening on the given Standort."""
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    group_name = f"standort_{standort_id or 'global'}"
    async_to_sync(channel_layer.group_send)(
        group_name,
        {
            "type": "domain_event",
            "payload": {"event": event_type, "data": data},
        },
    )
