"""
Account Status Email Service (Application Layer)
Handles sending account activation, deactivation, and pending verification emails.
"""

from django.conf import settings
from django.core.mail import send_mail


def send_account_status_email(
    recipient_email: str,
    username: str,
    is_active: bool,
    reason: str = '',
    is_new_pending: bool = False,
) -> bool:
    """Send account activation/deactivation notification email."""
    if not recipient_email:
        return False

    if is_active:
        subject = '[FishPro] Akun Anda Telah Diaktifkan'
        body = (
            f'Halo {username},\n\n'
            'Akun FishPro Anda telah diverifikasi dan diaktifkan oleh administrator pelabuhan.\n'
            'Anda sekarang dapat masuk menggunakan username dan kata sandi Anda.\n'
        )
    elif is_new_pending:
        subject = '[FishPro] Pendaftaran Diterima - Akun Menunggu Verifikasi'
        body = (
            f'Halo {username},\n\n'
            'Pendaftaran akun FishPro Anda telah diterima dan saat ini berstatus dinonaktifkan sementara '
            'menunggu verifikasi admin/staf pelabuhan.\n'
            'Kami akan mengirimkan email pemberitahuan setelah akun Anda diverifikasi.\n'
        )
    else:
        subject = '[FishPro] Akun Anda Telah Dinonaktifkan'
        reason_line = f'\nAlasan: {reason}\n' if reason else '\n'
        body = (
            f'Halo {username},\n\n'
            'Akun FishPro Anda saat ini telah dinonaktifkan oleh administrator pelabuhan.'
            f'{reason_line}\n'
            'Silakan hubungi staf atau administrator pelabuhan jika memerlukan informasi lebih lanjut.\n'
        )

    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'FishPro <noreply@fishpro.id>'),
            recipient_list=[recipient_email],
            fail_silently=True,
        )
        return True
    except Exception:
        return False
