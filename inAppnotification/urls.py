from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path(
        'login/',
        auth_views.LoginView.as_view(
            template_name='notification/login.html',
            redirect_authenticated_user=True,
        ),
        name='login',
    ),
    path('signup/', views.signup_view, name='signup'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('api/notifications/', views.api_notifications_list, name='api_notifications_list'),
    path('api/notifications/send/', views.api_notifications_send, name='api_notifications_send'),
    path(
        'api/notifications/read-all/',
        views.api_notifications_read_all,
        name='api_notifications_read_all',
    ),
    path(
        'api/notifications/clear-read/',
        views.api_notifications_clear_read,
        name='api_notifications_clear_read',
    ),
    path(
        'api/notifications/<int:notification_id>/read/',
        views.api_notification_read,
        name='api_notification_read',
    ),
    path(
        'api/notifications/<int:notification_id>/delete/',
        views.api_notification_delete,
        name='api_notification_delete',
    ),
]
