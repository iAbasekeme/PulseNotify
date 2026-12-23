from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .models import Notification
from .services import (
    get_unread_count,
    mark_all_read,
    mark_notification_read,
    user_group_name,
)


class NotificationConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope.get('user')
        if not user or user.is_anonymous:
            await self.close(code=4401)
            return

        self.user = user
        self.group_name = user_group_name(user.id)

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

        unread_count = await database_sync_to_async(get_unread_count)(user.id)
        await self.send_json({
            'event': 'connection.ready',
            'unread_count': unread_count,
        })

    async def disconnect(self, close_code):
        if hasattr(self, 'group_name'):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        action = content.get('action')

        if action == 'ping':
            await self.send_json({'event': 'pong'})
            return

        if action == 'mark_read':
            notification_id = content.get('id')
            if notification_id:
                await self._mark_single_read(notification_id)
            return

        if action == 'mark_all_read':
            await database_sync_to_async(mark_all_read)(self.user)
            return

    async def notification_event(self, event):
        await self.send_json(event['payload'])

    @database_sync_to_async
    def _mark_single_read(self, notification_id):
        notification = Notification.objects.filter(
            id=notification_id,
            recipient=self.user,
        ).first()
        if notification:
            mark_notification_read(notification, is_read=True)
