import json

from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from notification.asgi import application

from .models import Notification
from .services import mark_all_read, notify_all, notify_user

User = get_user_model()


class NotificationModelAndServiceTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username='alice', password='password123')
        self.bob = User.objects.create_user(username='bob', password='password123')

    def test_notify_user_creates_notification(self):
        notif = notify_user(
            recipient=self.alice,
            actor=self.bob,
            title='Hello Alice',
            message='Welcome aboard!',
            level=Notification.Level.SUCCESS,
            category=Notification.Category.MESSAGE,
        )
        self.assertEqual(Notification.objects.count(), 1)
        self.assertFalse(notif.is_read)
        self.assertIsNone(notif.read_at)
        self.assertEqual(notif.to_dict()['actor'], 'bob')

    def test_mark_read_and_unread(self):
        notif = notify_user(self.alice, 'Ping', 'Test message')
        self.assertTrue(notif.mark_as_read())
        self.assertTrue(notif.is_read)
        self.assertIsNotNone(notif.read_at)
        self.assertFalse(notif.mark_as_read())

        self.assertTrue(notif.mark_as_unread())
        self.assertFalse(notif.is_read)
        self.assertIsNone(notif.read_at)

    def test_notify_all_broadcasts_to_all_active_users(self):
        created = notify_all(
            title='Maintenance Window',
            message='Scheduled downtime tonight.',
            actor=self.alice,
            level=Notification.Level.WARNING,
        )
        self.assertEqual(len(created), 2)
        self.assertEqual(Notification.objects.filter(recipient=self.alice).count(), 1)
        self.assertEqual(Notification.objects.filter(recipient=self.bob).count(), 1)

    def test_mark_all_read(self):
        notify_user(self.alice, 'One', 'Body 1')
        notify_user(self.alice, 'Two', 'Body 2')
        updated = mark_all_read(self.alice)
        self.assertEqual(updated, 2)
        self.assertEqual(Notification.objects.filter(recipient=self.alice, is_read=False).count(), 0)


class NotificationAPITests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username='alice', password='password123')
        self.bob = User.objects.create_user(username='bob', password='password123')
        self.client.login(username='alice', password='password123')

    def test_dashboard_requires_login(self):
        self.client.logout()
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/login/', resp.url)

    def test_send_list_read_and_delete_flow(self):
        send_resp = self.client.post(
            reverse('api_notifications_send'),
            data=json.dumps({
                'recipient': 'self',
                'title': 'Deploy Complete',
                'message': 'v1.0 is live',
                'level': 'success',
                'category': 'system',
            }),
            content_type='application/json',
        )
        self.assertEqual(send_resp.status_code, 201)
        notif_id = send_resp.json()['notification']['id']

        list_resp = self.client.get(reverse('api_notifications_list') + '?filter=unread')
        self.assertEqual(list_resp.status_code, 200)
        payload = list_resp.json()
        self.assertEqual(payload['unread_count'], 1)
        self.assertEqual(len(payload['notifications']), 1)

        read_resp = self.client.post(
            reverse('api_notification_read', args=[notif_id]),
            data=json.dumps({'is_read': True}),
            content_type='application/json',
        )
        self.assertEqual(read_resp.status_code, 200)
        self.assertEqual(read_resp.json()['unread_count'], 0)

        del_resp = self.client.delete(reverse('api_notification_delete', args=[notif_id]))
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(Notification.objects.count(), 0)

    def test_cannot_modify_other_users_notification(self):
        bob_notif = notify_user(self.bob, 'Private', 'Only for Bob')
        resp = self.client.post(
            reverse('api_notification_read', args=[bob_notif.id]),
            data=json.dumps({'is_read': True}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 404)


class NotificationWebSocketTests(TransactionTestCase):
    async def test_unauthenticated_websocket_is_rejected(self):
        communicator = WebsocketCommunicator(
            application,
            '/ws/notifications/',
            headers=[(b'origin', b'http://localhost')],
        )
        connected, close_code = await communicator.connect()
        self.assertFalse(connected)
        self.assertEqual(close_code, 4401)

    async def test_authenticated_user_receives_live_notification(self):
        user = await sync_to_async(User.objects.create_user)(
            username='ws_user',
            password='password123',
        )
        await sync_to_async(self.client.login)(username='ws_user', password='password123')
        session_cookie = self.client.cookies['sessionid'].value

        communicator = WebsocketCommunicator(
            application,
            '/ws/notifications/',
            headers=[
                (b'origin', b'http://localhost'),
                (b'cookie', f'sessionid={session_cookie}'.encode('ascii')),
            ],
        )

        connected, _ = await communicator.connect()
        self.assertTrue(connected)

        ready_msg = await communicator.receive_json_from()
        self.assertEqual(ready_msg['event'], 'connection.ready')
        self.assertEqual(ready_msg['unread_count'], 0)

        await sync_to_async(notify_user)(
            recipient=user,
            title='Live Alert',
            message='Delivered over WebSockets!',
            level=Notification.Level.INFO,
        )

        pushed = await communicator.receive_json_from()
        self.assertEqual(pushed['event'], 'notification.new')
        self.assertEqual(pushed['unread_count'], 1)
        self.assertEqual(pushed['notification']['title'], 'Live Alert')

        await communicator.disconnect()
