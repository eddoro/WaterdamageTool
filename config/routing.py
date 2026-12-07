"""WebSocket URL routing for Django Channels live updates."""

from django.urls import path

from config.consumers import LiveUpdateConsumer

websocket_urlpatterns = [
    path("ws/updates/", LiveUpdateConsumer.as_asgi()),
]
