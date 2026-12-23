from django.conf import settings
from django.db import models
from django.utils import timezone


class Notification(models.Model):
    class Level(models.TextChoices):
        INFO = 'info', 'Info'
        SUCCESS = 'success', 'Success'
        WARNING = 'warning', 'Warning'
        ERROR = 'error', 'Error'

    class Category(models.TextChoices):
        SYSTEM = 'system', 'System'
        MESSAGE = 'message', 'Message'
        MENTION = 'mention', 'Mention'
        ALERT = 'alert', 'Alert'

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sent_notifications',
    )
    title = models.CharField(max_length=160)
    message = models.TextField()
    level = models.CharField(
        max_length=16,
        choices=Level.choices,
        default=Level.INFO,
    )
    category = models.CharField(
        max_length=24,
        choices=Category.choices,
        default=Category.SYSTEM,
    )
    action_url = models.CharField(max_length=500, blank=True, default='')
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read', '-created_at']),
        ]

    def __str__(self) -> str:
        return f'[{self.level.upper()}] {self.title} -> {self.recipient}'

    def mark_as_read(self, save: bool = True) -> bool:
        if self.is_read:
            return False
        self.is_read = True
        self.read_at = timezone.now()
        if save:
            self.save(update_fields=['is_read', 'read_at'])
        return True

    def mark_as_unread(self, save: bool = True) -> bool:
        if not self.is_read:
            return False
        self.is_read = False
        self.read_at = None
        if save:
            self.save(update_fields=['is_read', 'read_at'])
        return True

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'title': self.title,
            'message': self.message,
            'level': self.level,
            'category': self.category,
            'action_url': self.action_url,
            'is_read': self.is_read,
            'read_at': self.read_at.isoformat() if self.read_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'actor': self.actor.username if self.actor else 'System',
            'actor_id': self.actor_id,
            'recipient': self.recipient.username,
            'recipient_id': self.recipient_id,
        }
