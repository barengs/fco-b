from django.urls import path
from . import views

urlpatterns = [
    path("", views.list_notifications, name="notifications-list"),
    path("<int:pk>/", views.delete_notification, name="notifications-delete"),
    path("<int:pk>/read/", views.mark_notification_read, name="notifications-mark-read"),
    path("read-all/", views.mark_all_notifications_read, name="notifications-read-all"),
    path("clear/", views.clear_notifications, name="notifications-clear"),
]
