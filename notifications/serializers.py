from rest_framework import serializers
from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = [
            'id',
            'title',
            'message',
            'category',
            'severity',
            'action_url',
            'is_read',
            'read_at',
            'created_at',
            'metadata',
        ]
        read_only_fields = fields
