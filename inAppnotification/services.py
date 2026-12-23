from typing import Iterable, Optional

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.contrib.auth import get_user_model
from django.utils import timezone

from .models import Notification

User = get_user_model()


def user_group_name(user_id: int) -> str:
    return f'user_{user_id}_notifications'


def get_unread_count(user_id: int) -> int:
    return Notification.objects.filter(recipient_id=user_id, is_read=False).count()


def _send_group_event(user_id: int, payload: dict) -> None:
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    async_to_sync(channel_layer.group_send)(
        user_group_name(user_id),
        {
            'type': 'notification_event',
            'payload': payload,
        },
    )


def broadcast_notification(notification: Notification) -> None:
    """Push an already-saved Notification to its recipient over WebSockets."""
    unread_count = get_unread_count(notification.recipient_id)
    _send_group_event(
        notification.recipient_id,
        {
            'event': 'notification.new',
            'notification': notification.to_dict(),
            'unread_count': unread_count,
        },
    )


def notify_user(
    recipient,
    title: str,
    message: str,
    *,
    actor=None,
    level: str = Notification.Level.INFO,
    category: str = Notification.Category.SYSTEM,
    action_url: str = '',
) -> Notification:
    """Persist a notification for a single user and deliver it in real time."""
    notification = Notification.objects.create(
        recipient=recipient,
        actor=actor,
        title=title.strip(),
        message=message.strip(),
        level=level,
        category=category,
        action_url=(action_url or '').strip(),
    )
    broadcast_notification(notification)
    return notification


def notify_users(
    recipients: Iterable,
    title: str,
    message: str,
    *,
    actor=None,
    level: str = Notification.Level.INFO,
    category: str = Notification.Category.SYSTEM,
    action_url: str = '',
) -> list[Notification]:
    """Persist and deliver a notification to multiple users."""
    created = []
    for recipient in recipients:
        created.append(
            notify_user(
                recipient=recipient,
                title=title,
                message=message,
                actor=actor,
                level=level,
                category=category,
                action_url=action_url,
            )
        )
    return created


def notify_all(
    title: str,
    message: str,
    *,
    actor=None,
    level: str = Notification.Level.INFO,
    category: str = Notification.Category.SYSTEM,
    action_url: str = '',
    exclude_actor: bool = False,
) -> list[Notification]:
    """Broadcast a notification to all active users."""
    qs = User.objects.filter(is_active=True)
    if exclude_actor and actor is not None:
        qs = qs.exclude(pk=actor.pk)
    return notify_users(
        qs,
        title=title,
        message=message,
        actor=actor,
        level=level,
        category=category,
        action_url=action_url,
    )


def mark_notification_read(notification: Notification, is_read: bool = True) -> int:
    """Toggle read state and sync across all of the user's connected sessions."""
    changed = notification.mark_as_read() if is_read else notification.mark_as_unread()
    unread_count = get_unread_count(notification.recipient_id)
    if changed:
        _send_group_event(
            notification.recipient_id,
            {
                'event': 'notification.updated',
                'notification': notification.to_dict(),
                'unread_count': unread_count,
            },
        )
    return unread_count


def mark_all_read(user) -> int:
    """Mark all unread notifications for a user as read and sync live."""
    updated = Notification.objects.filter(recipient=user, is_read=False).update(
        is_read=True,
        read_at=timezone.now(),
    )
    _send_group_event(
        user.id,
        {
            'event': 'notification.read_all',
            'unread_count': 0,
        },
    )
    return updated


def delete_notification(notification: Notification) -> int:
    """Delete a notification and sync removal across open sessions."""
    notification_id = notification.id
    recipient_id = notification.recipient_id
    notification.delete()
    unread_count = get_unread_count(recipient_id)
    _send_group_event(
        recipient_id,
        {
            'event': 'notification.deleted',
            'id': notification_id,
            'unread_count': unread_count,
        },
    )
    return unread_count
