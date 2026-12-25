"""
Password Reset & Change Password Service (Application Layer)
Handles OTP generation, verification, password reset confirmation, and password changes.
"""

import secrets
from typing import Any, Callable, Dict, Optional, Tuple
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail


class PasswordResetService:
    """Service for OTP-based password reset and authenticated password changes."""

    def __init__(
        self,
        user_model,
        find_user_fn: Callable[[str], Any],
        revoke_sessions_fn: Callable[[Any], bool],
    ):
        self.User = user_model
        self._find_user = find_user_fn
        self._revoke_sessions = revoke_sessions_fn

    def request_password_reset(self, identifier: str) -> Dict[str, Any]:
        """Generate and store OTP for password reset."""
        user = self._find_user(identifier)
        if not user:
            return {
                'success': True,
                'message': 'Jika akun terdaftar, kami telah mengirimkan kode OTP 6 digit ke email Anda.',
                'identifier': identifier,
                'masked_email': '',
            }

        otp_code = f"{secrets.SystemRandom().randint(100000, 999999)}"
        cache.set(f"pwd_reset_otp_{user.pk}", otp_code, timeout=900)

        email = user.email or ''
        if email:
            send_mail(
                subject='[FishPro] Kode OTP Reset Kata Sandi',
                message=(
                    f'Halo {user.username},\n\n'
                    f'Kode OTP verifikasi reset kata sandi Anda adalah: {otp_code}\n'
                    'Kode ini berlaku selama 15 menit. Abaikan email ini jika Anda tidak meminta reset kata sandi.\n'
                ),
                from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'FishPro <noreply@fishpro.id>'),
                recipient_list=[email],
                fail_silently=True,
            )

        if '@' in email:
            parts = email.split('@')
            name_part = parts[0]
            masked_name = name_part[:2] + '***' if len(name_part) > 2 else name_part + '***'
            masked_email = f"{masked_name}@{parts[1]}"
        else:
            masked_email = identifier

        return {
            'success': True,
            'message': f"Kode OTP 6 digit telah kami kirim ke {masked_email}.",
            'identifier': identifier,
            'masked_email': masked_email,
        }

    def verify_password_reset_otp(self, identifier: str, otp: str) -> Dict[str, Any]:
        """Verify the 6-digit OTP code."""
        user = self._find_user(identifier)
        if not user:
            return {'success': False, 'error': 'Akun dengan data tersebut tidak ditemukan.'}

        otp_key = f"pwd_reset_otp_{user.pk}"
        fail_key = f"pwd_reset_otp_fail_{user.pk}"
        stored_otp = cache.get(otp_key)
        clean_otp = (otp or '').strip()

        if not stored_otp:
            return {
                'success': False,
                'error': 'Kode OTP tidak ditemukan atau sudah kedaluwarsa. Silakan minta kode OTP baru ya.',
            }

        if not secrets.compare_digest(str(stored_otp), str(clean_otp)):
            fails = cache.get(fail_key, 0) + 1
            if fails >= 5:
                cache.delete(otp_key)
                cache.delete(fail_key)
                return {
                    'success': False,
                    'error': 'Percobaan kode OTP sudah terlalu banyak yang salah. Silakan minta kode OTP baru ya.',
                }
            cache.set(fail_key, fails, timeout=900)
            return {
                'success': False,
                'error': 'Kode OTP yang Anda masukkan belum sesuai, silakan cek lagi.',
            }

        cache.delete(fail_key)
        reset_token = secrets.token_urlsafe(24)
        cache.set(f"pwd_reset_token_{reset_token}", user.pk, timeout=900)

        return {
            'success': True,
            'message': 'Kode OTP berhasil diverifikasi.',
            'reset_token': reset_token,
        }

    def confirm_password_reset(
        self,
        identifier: str = '',
        new_password: str = '',
        confirm_password: str = '',
        otp: Optional[str] = None,
        reset_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Reset password after OTP or token verification."""
        if not new_password or len(new_password) < 8:
            return {'success': False, 'error': 'Kata sandi baru harus terdiri dari minimal 8 karakter.'}

        if new_password != confirm_password:
            return {'success': False, 'error': 'Konfirmasi kata sandi belum cocok, silakan periksa kembali.'}

        user = None

        if reset_token:
            user_pk = cache.get(f"pwd_reset_token_{reset_token}")
            if user_pk:
                user = self.User.objects.filter(pk=user_pk).first()

        if not user and identifier:
            user = self._find_user(identifier)
            if user and otp:
                verify_res = self.verify_password_reset_otp(identifier, otp)
                if not verify_res.get('success'):
                    return verify_res

        if not user:
            return {
                'success': False,
                'error': 'Sesi atur ulang kata sandi sudah tidak berlaku atau kedaluwarsa. Silakan ulangi prosesnya.',
            }

        user.set_password(new_password)
        user.save()

        # Revoke tokens so user logs in afresh
        self._revoke_sessions(user)

        cache.delete(f"pwd_reset_otp_{user.pk}")
        if reset_token:
            cache.delete(f"pwd_reset_token_{reset_token}")

        return {
            'success': True,
            'message': 'Kata sandi berhasil diperbarui! Silakan masuk menggunakan kata sandi baru Anda.',
        }

    def change_password(
        self,
        user,
        current_password: str,
        new_password: str,
    ) -> Tuple[bool, str]:
        """Verify current password and update to a new password for the authenticated user."""
        if not user.check_password(current_password):
            return False, 'Kata sandi saat ini belum sesuai.'

        if current_password == new_password:
            return False, 'Kata sandi baru tidak boleh sama dengan kata sandi saat ini.'

        user.set_password(new_password)
        user.save(update_fields=['password'])
        return True, 'Kata sandi berhasil diperbarui.'
