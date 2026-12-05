from django.conf import settings
from django.db import models


class Notification(models.Model):
    """Per-user notification record with role-tailored natural messages."""

    CATEGORY_CHOICES = [
        ('catch', 'Tangkapan'),
        ('quota', 'Kuota'),
        ('iot', 'Timbangan IoT'),
        ('fleet', 'Armada'),
        ('account', 'Akun'),
        ('blockchain', 'Blockchain'),
    ]

    SEVERITY_CHOICES = [
        ('info', 'Info'),
        ('success', 'Berhasil'),
        ('warning', 'Peringatan'),
        ('critical', 'Penting'),
    ]

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
        verbose_name='Penerima',
    )
    title = models.CharField(max_length=160, verbose_name='Judul')
    message = models.TextField(verbose_name='Pesan')
    category = models.CharField(
        max_length=32,
        choices=CATEGORY_CHOICES,
        default='info',
        verbose_name='Kategori',
    )
    severity = models.CharField(
        max_length=16,
        choices=SEVERITY_CHOICES,
        default='info',
        verbose_name='Tingkat',
    )
    action_url = models.CharField(
        max_length=255,
        blank=True,
        default='',
        verbose_name='Tautan Aksi',
    )
    is_read = models.BooleanField(default=False, db_index=True, verbose_name='Dibaca')
    read_at = models.DateTimeField(null=True, blank=True, verbose_name='Waktu Dibaca')
    is_dismissed = models.BooleanField(default=False, db_index=True, verbose_name='Dihapus')
    dedupe_key = models.CharField(
        max_length=160,
        blank=True,
        default='',
        db_index=True,
        verbose_name='Kunci Deduplikasi',
    )
    metadata = models.JSONField(default=dict, blank=True, verbose_name='Metadata')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True, verbose_name='Dibuat Pada')

    class Meta:
        verbose_name = 'Notifikasi'
        verbose_name_plural = 'Notifikasi'
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(fields=['recipient', 'is_read', '-created_at']),
            models.Index(fields=['recipient', 'is_dismissed', '-created_at']),
            models.Index(fields=['recipient', 'dedupe_key']),
        ]

    def __str__(self):
        return f"[{self.recipient_id}] {self.title}"
