import json

from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .models import Notification
from .services import (
    delete_notification,
    get_unread_count,
    mark_all_read,
    mark_notification_read,
    notify_all,
    notify_user,
)

User = get_user_model()


def _parse_json_body(request):
    if not request.body:
        return {}
    try:
        return json.loads(request.body.decode('utf-8'))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            notify_user(
                recipient=user,
                title='Welcome to PulseNotify!',
                message=(
                    'Your real-time notification center is ready. '
                    'Try sending yourself a test notification or open another tab as a second user.'
                ),
                level=Notification.Level.SUCCESS,
                category=Notification.Category.SYSTEM,
            )
            return redirect('dashboard')
    else:
        form = UserCreationForm()

    return render(request, 'notification/signup.html', {'form': form})


@login_required
def dashboard(request):
    users = User.objects.filter(is_active=True).order_by('username').values('id', 'username')
    context = {
        'users': list(users),
        'levels': Notification.Level.choices,
        'categories': Notification.Category.choices,
        'unread_count': get_unread_count(request.user.id),
    }
    return render(request, 'notification/dashboard.html', context)


@login_required
@require_GET
def api_notifications_list(request):
    qs = Notification.objects.select_related('actor', 'recipient').filter(
        recipient=request.user
    )

    status_filter = request.GET.get('filter', 'all')
    if status_filter == 'unread':
        qs = qs.filter(is_read=False)
    elif status_filter == 'read':
        qs = qs.filter(is_read=True)

    level = request.GET.get('level')
    if level in Notification.Level.values:
        qs = qs.filter(level=level)

    category = request.GET.get('category')
    if category in Notification.Category.values:
        qs = qs.filter(category=category)

    try:
        limit = max(1, min(int(request.GET.get('limit', 50)), 200))
    except ValueError:
        limit = 50

    notifications = [n.to_dict() for n in qs[:limit]]
    return JsonResponse({
        'notifications': notifications,
        'unread_count': get_unread_count(request.user.id),
        'total_count': Notification.objects.filter(recipient=request.user).count(),
    })


@login_required
@require_POST
def api_notification_read(request, notification_id):
    notification = get_object_or_404(
        Notification,
        id=notification_id,
        recipient=request.user,
    )
    data = _parse_json_body(request)
    if data is None:
        return JsonResponse({'error': 'Invalid JSON payload.'}, status=400)

    is_read = bool(data.get('is_read', True))
    unread_count = mark_notification_read(notification, is_read=is_read)
    return JsonResponse({
        'notification': notification.to_dict(),
        'unread_count': unread_count,
    })


@login_required
@require_POST
def api_notifications_read_all(request):
    updated = mark_all_read(request.user)
    return JsonResponse({
        'updated': updated,
        'unread_count': 0,
    })


@login_required
@require_http_methods(['DELETE', 'POST'])
def api_notification_delete(request, notification_id):
    notification = get_object_or_404(
        Notification,
        id=notification_id,
        recipient=request.user,
    )
    unread_count = delete_notification(notification)
    return JsonResponse({
        'deleted': True,
        'id': notification_id,
        'unread_count': unread_count,
    })


@login_required
@require_http_methods(['DELETE', 'POST'])
def api_notifications_clear_read(request):
    deleted_count, _ = Notification.objects.filter(
        recipient=request.user,
        is_read=True,
    ).delete()
    return JsonResponse({
        'deleted_count': deleted_count,
        'unread_count': get_unread_count(request.user.id),
    })


@login_required
@require_POST
def api_notifications_send(request):
    data = _parse_json_body(request)
    if data is None:
        return JsonResponse({'error': 'Invalid JSON payload.'}, status=400)

    title = (data.get('title') or '').strip()
    message = (data.get('message') or '').strip()
    level = data.get('level') or Notification.Level.INFO
    category = data.get('category') or Notification.Category.SYSTEM
    action_url = (data.get('action_url') or '').strip()
    recipient_target = data.get('recipient', 'self')

    if not title:
        return JsonResponse({'error': 'Title is required.'}, status=400)
    if not message:
        return JsonResponse({'error': 'Message is required.'}, status=400)
    if level not in Notification.Level.values:
        return JsonResponse({'error': 'Invalid notification level.'}, status=400)
    if category not in Notification.Category.values:
        return JsonResponse({'error': 'Invalid notification category.'}, status=400)

    if recipient_target == 'all':
        created = notify_all(
            title=title,
            message=message,
            actor=request.user,
            level=level,
            category=category,
            action_url=action_url,
        )
        return JsonResponse(
            {
                'sent_count': len(created),
                'notifications': [n.to_dict() for n in created],
            },
            status=201,
        )

    if recipient_target == 'self':
        recipient = request.user
    else:
        try:
            recipient = User.objects.get(pk=int(recipient_target), is_active=True)
        except (ValueError, TypeError, User.DoesNotExist):
            return JsonResponse({'error': 'Recipient user not found.'}, status=404)

    notification = notify_user(
        recipient=recipient,
        title=title,
        message=message,
        actor=request.user,
        level=level,
        category=category,
        action_url=action_url,
    )
    return JsonResponse(
        {
            'sent_count': 1,
            'notification': notification.to_dict(),
        },
        status=201,
    )
