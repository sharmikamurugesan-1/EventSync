import json
from urllib.parse import parse_qs
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.tokens import AccessToken
from apps.permissions.drf_permissions import user_can_access_event
from apps.permissions.models import Role

User = get_user_model()


@database_sync_to_async
def _authenticate_ws(query_string: bytes, event_id: int):
    params = parse_qs(query_string.decode("utf-8"))
    token_list = params.get("token", [])
    if not token_list:
        return None
    try:
        access = AccessToken(token_list[0])
        user = User.objects.filter(pk=access["user_id"], is_active=True).first()
        if not user:
            return None
        if user.has_role(Role.SUPER_ADMIN, Role.ADMIN):
            return user
        if user.has_role(Role.ORGANIZER, Role.STAFF, Role.VOLUNTEER) and user_can_access_event(user, event_id):
            return user
        return None
    except Exception:
        return None


class CheckInLiveConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.event_id = int(self.scope["url_route"]["kwargs"]["event_id"])
        user = await _authenticate_ws(self.scope.get("query_string", b""), self.event_id)
        if not user:
            await self.close(code=4403)
            return

        self.group_name = f"event_checkin_{self.event_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        await self.send(text_data=json.dumps({"type": "connected", "event_id": self.event_id}))

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def checkin_update(self, event):
        await self.send(text_data=json.dumps(event["payload"]))
