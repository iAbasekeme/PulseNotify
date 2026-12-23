from django.contrib import admin
from django.utils import timezone

from .models import Notification
from .services import broadcast_notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'recipient', 'actor', 'level', 'category', 'is_read', 'created_at')
    list_filter = ('level', 'category', 'is_read', 'created_at')
    search_fields = ('title', 'message', 'recipient__username', 'actor__username')
    readonly_fields = ('created_at', 'read_at')
    autocomplete_fields = ()
    actions = ('mark_selected_read', 'mark_selected_unread')

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change:
            broadcast_notification(obj)

    @admin.action(description='Mark selected notifications as read')
    def mark_selected_read(self, request, queryset):
        queryset.filter(is_read=False).update(is_read=True, read_at=timezone.now())

    @admin.action(description='Mark selected notifications as unread')
    def mark_selected_unread(self, request, queryset):
        queryset.filter(is_read=True).update(is_read=False, read_at=None)
