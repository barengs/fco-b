from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Notification
from .serializers import NotificationSerializer
from .services import sync_live_alerts_for_user


@extend_schema(
    tags=["Notifications"],
    summary="Daftar notifikasi pengguna",
    description="Mengembalikan notifikasi milik pengguna yang sedang login beserta jumlah belum dibaca.",
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_notifications(request):
    sync_live_alerts_for_user(request.user)

    qs = Notification.objects.filter(recipient=request.user)
    unread_count = qs.filter(is_read=False).count()

    unread_only = str(request.query_params.get("unread_only", "")).lower() in (
        "1",
        "true",
        "yes",
    )
    if unread_only:
        qs = qs.filter(is_read=False)

    try:
        limit = min(50, max(1, int(request.query_params.get("limit", 25))))
    except (TypeError, ValueError):
        limit = 25

    items = qs[:limit]
    serializer = NotificationSerializer(items, many=True)
    return Response(
        {
            "status": "success",
            "unread_count": unread_count,
            "results": serializer.data,
        }
    )


@extend_schema(
    tags=["Notifications"],
    summary="Tandai satu notifikasi sudah dibaca",
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def mark_notification_read(request, pk: int):
    notif = Notification.objects.filter(pk=pk, recipient=request.user).first()
    if not notif:
        return Response(
            {"error": "Notifikasi tidak ditemukan."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if not notif.is_read:
        notif.is_read = True
        notif.read_at = timezone.now()
        notif.save(update_fields=["is_read", "read_at"])

    unread_count = Notification.objects.filter(
        recipient=request.user, is_read=False
    ).count()
    return Response(
        {
            "status": "success",
            "unread_count": unread_count,
        }
    )


@extend_schema(
    tags=["Notifications"],
    summary="Tandai semua notifikasi sudah dibaca",
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def mark_all_notifications_read(request):
    Notification.objects.filter(recipient=request.user, is_read=False).update(
        is_read=True,
        read_at=timezone.now(),
    )
    return Response(
        {
            "status": "success",
            "unread_count": 0,
        }
    )
