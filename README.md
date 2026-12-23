# ⚡ PulseNotify — Real-Time In-App Notification Engine

> Instant, persistent, user-scoped in-app notifications powered by **Django 5**, **Django Channels 4**, and **Daphne**.

## Features
- **Persistent Notifications**: Stored in Django ORM (`Notification` model) with severity levels (`info`, `success`, `warning`, `error`), categories (`system`, `message`, `mention`, `alert`), read/unread tracking, optional sender (`actor`), and action links.
- **User-Scoped WebSockets**: Authenticated `/ws/notifications/` endpoint using `AsyncJsonWebsocketConsumer` with automatic reconnect and multi-tab read/delete state synchronization.
- **Service Layer**: Clean `notify_user(...)`, `notify_users(...)`, and `notify_all(...)` helpers in `inAppnotification/services.py` that persist and broadcast in one call.
- **JSON API**: Endpoints for listing/filtering notifications, marking read/unread, marking all read, clearing read items, deleting, and sending notifications.
- **Polished UI**: Login/Sign-up, navbar bell icon with live unread badge & dropdown, filterable notification center, live toast popups, and an interactive composer with one-click presets.
- **Zero-Setup Dev Channel Layer**: Uses `InMemoryChannelLayer` by default in local development and switches automatically to `channels-redis` when `REDIS_URL` or `REDIS_HOST` is set.

## Quick Start

```bash
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

python manage.py migrate
python manage.py runserver
```

Then open `http://127.0.0.1:8000/` and create an account (or open two browsers/incognito windows with two users to test live cross-user delivery).

## Using Redis in Production / Multi-Process Mode

```bash
export REDIS_HOST=127.0.0.1
export REDIS_PORT=6379
# or:
export REDIS_URL=redis://127.0.0.1:6379/0
```

## Triggering Notifications from Python

```python
from django.contrib.auth import get_user_model
from inAppnotification.models import Notification
from inAppnotification.services import notify_user, notify_all

User = get_user_model()
user = User.objects.get(username="alice")

notify_user(
    recipient=user,
    title="Invoice Paid",
    message="Invoice #1042 has been paid.",
    level=Notification.Level.SUCCESS,
    category=Notification.Category.SYSTEM,
)
```

## Running Tests

```bash
python manage.py test
```
