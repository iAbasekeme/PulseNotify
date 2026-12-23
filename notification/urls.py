"""
URL configuration for PulseNotify (notification project).
"""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('inAppnotification/', RedirectView.as_view(url='/', permanent=False)),
    path('', include('inAppnotification.urls')),
]
