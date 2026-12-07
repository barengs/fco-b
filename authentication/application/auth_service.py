"""
Authentication Application Service (Application Layer)
Orchestrates authentication logic: login, registration, logout, token management.
"""

from typing import Dict, Any, Optional, Tuple
import secrets
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone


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

from ..domain.user_role import UserRole
from ..domain.user_profile import UserProfile
from ..infrastructure.token_service import TokenService


class AuthApplicationService:
    """
    Application service for authentication.
    Orchestrates domain entities and infrastructure services.
    """

    def __init__(self):
        self.User = get_user_model()
        self.token_service = TokenService()

    def _create_login_response(self, user, remember_me: bool = True) -> Dict[str, Any]:
        """Build standard authenticated payload with tokens, roles, and profile."""
        from rest_framework.authtoken.models import Token
        token, _ = Token.objects.get_or_create(user=user)
        refresh_token = self.token_service.generate_token(user, remember_me=remember_me)

        user_roles = []
        if hasattr(user, 'userrole_set'):
            user_roles = [ur.role.name for ur in user.userrole_set.all()]

        is_superadmin = (
            'superadmin' in user_roles or
            getattr(user, 'role', '') == 'superadmin' or
            user.is_superuser
        )
        is_admin = not is_superadmin and ('admin' in user_roles or getattr(user, 'role', '') == 'admin' or user.is_staff)
        is_regulator = 'regulator' in user_roles or getattr(user, 'role', '') == 'regulator'
        is_owner = 'owner' in user_roles or (hasattr(user, 'owner') and user.owner is not None)
        is_captain = 'captain' in user_roles or (hasattr(user, 'captain') and user.captain is not None)

        if is_superadmin:
            user_as = 'superadmin'
        elif is_admin:
            user_as = 'admin'
        elif is_regulator:
            user_as = 'regulator'
        elif is_captain:
            user_as = 'captain'
        elif is_owner:
            user_as = 'owner'
        else:
            user_as = 'user'

        computed_roles = list(user_roles) if user_roles else [getattr(user, 'role', 'user')]
        if is_superadmin and 'superadmin' not in computed_roles:
            computed_roles.insert(0, 'superadmin')

        # Permitted menus for the user based on RBAC
        permitted_menus = []
        try:
            from admin_module.models import Menu, RoleMenu
            if is_superadmin:
                for m in Menu.objects.filter(is_active=True).order_by('order'):
                    permitted_menus.append({
                        'name': m.name,
                        'url': m.url,
                        'icon': m.icon,
                        'can_view': True,
                        'can_create': True,
                        'can_edit': True,
                        'can_delete': True,
                    })
            else:
                rms = RoleMenu.objects.filter(
                    role__name__in=computed_roles,
                    can_view=True,
                    menu__is_active=True
                ).select_related('menu').order_by('menu__order')
                for rm in rms:
                    permitted_menus.append({
                        'name': rm.menu.name,
                        'url': rm.menu.url,
                        'icon': rm.menu.icon,
                        'can_view': rm.can_view,
                        'can_create': rm.can_create,
                        'can_edit': rm.can_edit,
                        'can_delete': rm.can_delete,
                    })
        except Exception:
            pass

        return {
            'token': token.key,
            'refresh_token': refresh_token.token,
            'refresh_expires_at': refresh_token.expires_at.isoformat(),
            'remember_me': remember_me,
            'user_id': user.pk,
            'username': user.username,
            'user_as': user_as,
            'roles': computed_roles,
            'auto_lock_minutes': int(getattr(user, 'auto_lock_minutes', 0) or 0),
            'profile': self.get_user_profile(user),
            'menus': permitted_menus,
        }

    def login(
        self,
        username: str,
        password: str,
        request=None,
        remember_me: bool = True,
    ) -> Optional[Dict[str, Any]]:
        """
        Authenticate user and return login result with token and profile.
        Includes cache-backed failed-attempt lockout per username.
        """
        from django.core.cache import cache

        clean_key = (username or '').strip().lower()
        fail_cache_key = f"auth_login_fail_{clean_key}"
        if clean_key and cache.get(fail_cache_key, 0) >= 5:
            return None

        user = authenticate(request=request, username=username, password=password)
        if not user:
            candidate = self._find_matching_login_candidate(username, password)
            if candidate and not candidate.is_active:
                is_pending = bool(getattr(candidate, 'is_pending_verification', False))
                if is_pending:
                    return {
                        'inactive_account': True,
                        'account_status': 'pending',
                        'error_code': 'account_pending',
                        'username': candidate.username,
                        'error': (
                            'Admin atau staf pelabuhan sedang memeriksa akun Anda. '
                            'Anda bisa masuk ke sistem setelah verifikasi disetujui.'
                        ),
                    }
                return {
                    'inactive_account': True,
                    'account_status': 'inactive',
                    'error_code': 'account_inactive',
                    'username': candidate.username,
                    'error': (
                        'Akun Anda sementara dinonaktifkan oleh admin atau staf pelabuhan. '
                        'Silakan hubungi admin pelabuhan untuk mengaktifkannya kembali.'
                    ),
                }
            if clean_key:
                cache.set(fail_cache_key, cache.get(fail_cache_key, 0) + 1, timeout=900)
            return None

        if clean_key:
            cache.delete(fail_cache_key)
        return self._create_login_response(user, remember_me=remember_me)

    def refresh_token(self, refresh_token_key: str) -> Dict[str, Any]:
        """
        Exchange valid refresh token for a fresh auth token and new refresh token.
        """
        from ..models import RefreshToken
        from rest_framework.authtoken.models import Token
        from datetime import datetime, timedelta

        if not refresh_token_key:
            return {'success': False, 'error': 'Refresh token belum diisi.', 'status_code': 400}

        try:
            refresh_token = RefreshToken.objects.get(token=refresh_token_key)
            if refresh_token.is_revoked:
                return {'success': False, 'error': 'Sesi Anda sudah tidak aktif. Silakan masuk kembali.', 'status_code': 401}
            if refresh_token.expires_at < timezone.now():
                return {'success': False, 'error': 'Sesi Anda sudah berakhir. Silakan masuk kembali.', 'status_code': 401}

            Token.objects.filter(user=refresh_token.user).delete()
            token = Token.objects.create(user=refresh_token.user)
            new_refresh = self.token_service.generate_token(refresh_token.user)
            refresh_token.is_revoked = True
            refresh_token.save()

            return {
                'success': True,
                'data': {
                    'token': token.key,
                    'refresh_token': new_refresh.token,
                },
                'status_code': 200
            }
        except RefreshToken.DoesNotExist:
            return {'success': False, 'error': 'Refresh token tidak valid atau sudah tidak berlaku.', 'status_code': 401}

    def register(self, username: str, email: str, password: str,
                 role: str, full_name: str, **profile_kwargs) -> Optional[Dict[str, Any]]:
        """
        Register a new user with role and profile.
        """
        try:
            with transaction.atomic():
                user = self.User.objects.create_user(
                    username=username,
                    email=email,
                    password=password,
                    role=role,
                )
                user.is_active = True
                user.save()

                # Create/link profile based on role
                profile, pending_verification = self._create_user_profile(
                    user, role, full_name, **profile_kwargs
                )

                if pending_verification:
                    user.is_active = False
                    user.is_pending_verification = True
                    user.save(update_fields=['is_active', 'is_pending_verification'])

                    def _on_pending_commit():
                        send_account_status_email(
                            user.email,
                            user.username,
                            is_active=False,
                            is_new_pending=True,
                        )
                        try:
                            from notifications.services import notify_pending_account

                            notify_pending_account(user)
                        except Exception:
                            pass

                    transaction.on_commit(_on_pending_commit)
                    return {
                        'pending_verification': True,
                        'is_active': False,
                        'message': (
                            'Pendaftaran berhasil dikirim. Admin atau staf pelabuhan sedang memeriksa '
                            'akun Anda; Anda bisa masuk ke sistem setelah verifikasi disetujui.'
                        ),
                        'user_id': user.pk,
                        'username': user.username,
                        'role': user.role,
                        'user_as': user.role,
                        'roles': [user.role],
                        'profile': self._build_profile_response(user, role, profile),
                    }

                # Create token
                from rest_framework.authtoken.models import Token
                token = Token.objects.create(user=user)
                refresh_token = self.token_service.generate_token(user)

                return {
                    'pending_verification': False,
                    'is_active': True,
                    'token': token.key,
                    'refresh_token': refresh_token.token,
                    'user_id': user.pk,
                    'username': user.username,
                    'role': user.role,
                    'user_as': user.role,
                    'roles': [user.role],
                    'profile': self._build_profile_response(user, role, profile),
                }
        except ValueError as ve:
            return {'error_message': str(ve)}
        except Exception as e:
            return None

    def _find_login_candidates(self, identifier: str) -> list:
        """Collect all candidate users matching email, username, or ship registration number."""
        clean_id = (identifier or '').strip()
        if not clean_id:
            return []

        candidates = []
        seen_ids = set()

        def _add(u):
            if u is not None and u.pk not in seen_ids:
                seen_ids.add(u.pk)
                candidates.append(u)

        _add(self.User.objects.filter(email__iexact=clean_id).first())
        _add(self.User.objects.filter(username__iexact=clean_id).first())

        try:
            from ships.models import Ship
            ship = (
                Ship.objects.select_related('owner__user', 'captain__user')
                .filter(registration_number__iexact=clean_id)
                .first()
            )
            if ship:
                if ship.owner:
                    _add(getattr(ship.owner, 'user', None))
                if ship.captain:
                    _add(getattr(ship.captain, 'user', None))
        except Exception:
            pass

        return candidates

    def _find_matching_login_candidate(self, identifier: str, password: str):
        """Return candidate user whose password matches identifier lookup."""
        for candidate in self._find_login_candidates(identifier):
            if candidate.check_password(password):
                return candidate
        return None

    def find_user_by_identifier(self, identifier: str):
        """Find primary user by email, username, or ship registration number."""
        candidates = self._find_login_candidates(identifier)
        return candidates[0] if candidates else None

    def request_password_reset(self, identifier: str) -> Dict[str, Any]:
        """Generate and store OTP for password reset."""
        user = self.find_user_by_identifier(identifier)
        if not user:
            return {
                'success': True,
                'message': 'Jika akun terdaftar, kami telah mengirimkan kode OTP 6 digit ke email Anda.',
                'identifier': identifier,
                'masked_email': '',
            }

        import secrets
        from django.core.cache import cache

        # Cryptographically secure 6-digit OTP
        otp_code = f"{secrets.SystemRandom().randint(100000, 999999)}"
        cache.set(f"pwd_reset_otp_{user.pk}", otp_code, timeout=900)

        email = user.email or ''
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
        user = self.find_user_by_identifier(identifier)
        if not user:
            return {'success': False, 'error': 'Akun dengan data tersebut tidak ditemukan.'}

        from django.core.cache import cache
        otp_key = f"pwd_reset_otp_{user.pk}"
        fail_key = f"pwd_reset_otp_fail_{user.pk}"
        stored_otp = cache.get(otp_key)
        clean_otp = (otp or '').strip()

        if not stored_otp:
            return {'success': False, 'error': 'Kode OTP tidak ditemukan atau sudah kedaluwarsa. Silakan minta kode OTP baru ya.'}

        if not secrets.compare_digest(str(stored_otp), str(clean_otp)):
            fails = cache.get(fail_key, 0) + 1
            if fails >= 5:
                cache.delete(otp_key)
                cache.delete(fail_key)
                return {'success': False, 'error': 'Percobaan kode OTP sudah terlalu banyak yang salah. Silakan minta kode OTP baru ya.'}
            cache.set(fail_key, fails, timeout=900)
            return {'success': False, 'error': 'Kode OTP yang Anda masukkan belum sesuai, silakan cek lagi.'}

        cache.delete(fail_key)
        reset_token = secrets.token_urlsafe(24)
        cache.set(f"pwd_reset_token_{reset_token}", user.pk, timeout=900)

        return {
            'success': True,
            'message': 'Kode OTP berhasil diverifikasi.',
            'reset_token': reset_token
        }

    def confirm_password_reset(self, identifier: str = '', new_password: str = '',
                               confirm_password: str = '', otp: str = None,
                               reset_token: str = None) -> Dict[str, Any]:
        """Reset password after OTP or token verification."""
        if not new_password or len(new_password) < 8:
            return {'success': False, 'error': 'Kata sandi baru harus terdiri dari minimal 8 karakter.'}

        if new_password != confirm_password:
            return {'success': False, 'error': 'Konfirmasi kata sandi belum cocok, silakan periksa kembali.'}

        from django.core.cache import cache
        user = None

        if reset_token:
            user_pk = cache.get(f"pwd_reset_token_{reset_token}")
            if user_pk:
                user = self.User.objects.filter(pk=user_pk).first()

        if not user and identifier:
            user = self.find_user_by_identifier(identifier)
            if user and otp:
                verify_res = self.verify_password_reset_otp(identifier, otp)
                if not verify_res.get('success'):
                    return verify_res

        if not user:
            return {'success': False, 'error': 'Sesi atur ulang kata sandi sudah tidak berlaku atau kedaluwarsa. Silakan ulangi prosesnya.'}

        user.set_password(new_password)
        user.save()

        # Revoke tokens so user logs in afresh
        self.logout(user)

        cache.delete(f"pwd_reset_otp_{user.pk}")
        if reset_token:
            cache.delete(f"pwd_reset_token_{reset_token}")

        return {
            'success': True,
            'message': 'Kata sandi berhasil diperbarui! Silakan masuk menggunakan kata sandi baru Anda.'
        }

    def logout(self, user) -> bool:
        """Logout user by revoking tokens."""
        try:
            from rest_framework.authtoken.models import Token
            Token.objects.filter(user=user).delete()
            self.token_service.revoke_all_user_tokens(user)
            return True
        except Exception:
            return False

    def get_user_profile(self, user) -> Optional[Dict[str, Any]]:
        """Get user profile data based on role."""
        role = getattr(user, 'role', 'user')

        if role == 'superadmin':
            profile_dict = self._build_superadmin_profile(user)
        elif role == 'admin':
            profile_dict = self._build_admin_profile(user)
        elif role == 'regulator':
            profile_dict = self._build_regulator_profile(user)
        elif role == 'captain' and getattr(user, 'captain', None):
            profile_dict = self._build_captain_profile(user)
        elif role == 'owner' and getattr(user, 'owner', None):
            profile_dict = self._build_owner_profile(user)
        else:
            profile_dict = self._build_default_profile(user)

        profile_dict['auto_lock_minutes'] = int(getattr(user, 'auto_lock_minutes', 0) or 0)
        return profile_dict

    def update_user_profile(self, user, data: Dict[str, Any]) -> Dict[str, Any]:
        """Update the authenticated user's role-specific profile and preferences safely."""
        role = getattr(user, 'role', 'user')
        if getattr(user, 'is_superuser', False) and role not in ('superadmin', 'admin', 'regulator', 'owner', 'captain'):
            role = 'superadmin'

        with transaction.atomic():
            user_update_fields = []
            if 'email' in data:
                user.email = (data.get('email') or '').strip()
                user_update_fields.append('email')
            if 'auto_lock_minutes' in data and data.get('auto_lock_minutes') is not None:
                user.auto_lock_minutes = max(0, min(1440, int(data['auto_lock_minutes'])))
                user_update_fields.append('auto_lock_minutes')
            if user_update_fields:
                user.save(update_fields=user_update_fields)

            if role in ('superadmin', 'admin', 'regulator'):
                from admin_module.models import AdminProfile

                admin_profile, _ = AdminProfile.objects.get_or_create(user=user)
                updated_fields = []
                for field in ('full_name', 'email', 'phone', 'department', 'position'):
                    if field in data:
                        setattr(admin_profile, field, (data.get(field) or '').strip())
                        updated_fields.append(field)
                if updated_fields:
                    admin_profile.save(update_fields=updated_fields)

            elif role == 'owner' and getattr(user, 'owner', None):
                owner = user.owner
                updated_fields = []
                for field in ('full_name', 'email', 'phone', 'owner_type', 'address', 'contact_info'):
                    if field in data:
                        val = data.get(field)
                        setattr(owner, field, val.strip() if isinstance(val, str) else val)
                        updated_fields.append(field)
                if updated_fields:
                    owner.save(update_fields=updated_fields)

            elif role == 'captain' and getattr(user, 'captain', None):
                captain = user.captain
                updated_fields = []
                for field in ('full_name', 'email', 'phone', 'address', 'contact_info', 'years_of_experience'):
                    if field in data:
                        val = data.get(field)
                        setattr(captain, field, val.strip() if isinstance(val, str) else val)
                        updated_fields.append(field)
                if updated_fields:
                    captain.save(update_fields=updated_fields)

            else:
                if 'full_name' in data:
                    parts = (data.get('full_name') or '').strip().split(None, 1)
                    user.first_name = parts[0] if parts else ''
                    user.last_name = parts[1] if len(parts) > 1 else ''
                    user.save(update_fields=['first_name', 'last_name'])

        user.refresh_from_db()
        return self.get_user_profile(user) or self._build_default_profile(user)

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

    def _create_user_profile(self, user, role: str, full_name: str, **kwargs) -> Tuple[Any, bool]:
        """Link to an existing pre-registered profile or create a new one.
        Returns (profile, pending_verification).
        """
        if role == 'owner':
            from owners.models import Owner
            from ships.models import Ship

            ship_code = (kwargs.get('ship_code') or '').strip()
            matched_ship = None
            if ship_code:
                matched_ship = (
                    Ship.objects.select_related('owner', 'owner__user')
                    .filter(registration_number__iexact=ship_code)
                    .first()
                )
                if matched_ship is None:
                    raise ValueError(
                        'Nomor registrasi kapal tidak ditemukan di sistem. '
                        'Data kapal harus didaftarkan terlebih dahulu oleh Super Admin atau Staf Pelabuhan.'
                    )

            if matched_ship and matched_ship.owner:
                existing_owner = matched_ship.owner
                linked_owner_user = getattr(existing_owner, 'user', None)
                if linked_owner_user is not None:
                    if getattr(linked_owner_user, 'is_pending_verification', False):
                        raise ValueError('Akun pemilik kapal untuk nomor registrasi ini sedang diproses verifikasi admin.')
                    raise ValueError('Akun resmi pemilik kapal untuk nomor registrasi ini sudah terdaftar.')
                updated_fields = []
                if not existing_owner.email and (kwargs.get('email') or user.email):
                    existing_owner.email = kwargs.get('email') or user.email
                    updated_fields.append('email')
                if not existing_owner.phone and kwargs.get('phone'):
                    existing_owner.phone = kwargs.get('phone')
                    updated_fields.append('phone')
                if not existing_owner.address and kwargs.get('address'):
                    existing_owner.address = kwargs.get('address')
                    updated_fields.append('address')
                if updated_fields:
                    existing_owner.save(update_fields=updated_fields)
                user.owner = existing_owner
                user.save(update_fields=['owner'])
                return existing_owner, True

            reg_email = (kwargs.get('email') or user.email or '').strip()
            existing_unlinked_owner = None
            if reg_email:
                existing_unlinked_owner = (
                    Owner.objects.filter(email__iexact=reg_email, user__isnull=True)
                    .exclude(full_name__startswith='Owner of ')
                    .first()
                )

            if existing_unlinked_owner:
                updated_fields = []
                if not existing_unlinked_owner.phone and kwargs.get('phone'):
                    existing_unlinked_owner.phone = kwargs.get('phone')
                    updated_fields.append('phone')
                if not existing_unlinked_owner.address and kwargs.get('address'):
                    existing_unlinked_owner.address = kwargs.get('address')
                    updated_fields.append('address')
                if not existing_unlinked_owner.contact_info and kwargs.get('contact_info'):
                    existing_unlinked_owner.contact_info = kwargs.get('contact_info')
                    updated_fields.append('contact_info')
                if updated_fields:
                    existing_unlinked_owner.save(update_fields=updated_fields)
                user.owner = existing_unlinked_owner
                user.save(update_fields=['owner'])
                if matched_ship and matched_ship.owner is None:
                    matched_ship.owner = existing_unlinked_owner
                    matched_ship.save(update_fields=['owner'])
                return existing_unlinked_owner, True

            owner = Owner.objects.create(
                full_name=full_name or user.username,
                owner_type=kwargs.get('owner_type', 'individual'),
                contact_info=kwargs.get('contact_info', ''),
                email=kwargs.get('email', '') or user.email,
                phone=kwargs.get('phone', ''),
                address=kwargs.get('address', ''),
            )
            user.owner = owner
            user.save(update_fields=['owner'])
            if matched_ship and matched_ship.owner is None:
                matched_ship.owner = owner
                matched_ship.save(update_fields=['owner'])
                return owner, True
            if ship_code:
                return owner, True
            return owner, False
        elif role == 'captain':
            from owners.models import Captain, Owner
            from ships.models import Ship
            import uuid

            ship_code = (kwargs.get('ship_code') or '').strip()
            matched_ship = None
            if ship_code:
                matched_ship = (
                    Ship.objects.select_related('owner', 'captain', 'captain__user')
                    .filter(registration_number__iexact=ship_code)
                    .first()
                )
                if matched_ship is None:
                    raise ValueError(
                        'Nomor registrasi kapal tidak ditemukan di sistem. '
                        'Data kapal harus didaftarkan terlebih dahulu oleh Super Admin atau Staf Pelabuhan.'
                    )

            if matched_ship and matched_ship.captain:
                existing_ship_captain = matched_ship.captain
                if existing_ship_captain.user is not None:
                    if getattr(existing_ship_captain.user, 'is_pending_verification', False):
                        raise ValueError('Akun nahkoda untuk nomor registrasi kapal ini sedang diproses verifikasi admin.')
                    raise ValueError('Akun resmi nahkoda untuk nomor registrasi kapal ini sudah terdaftar.')
                existing_ship_captain.user = user
                updated_fields = ['user']
                if not existing_ship_captain.email and (kwargs.get('email') or user.email):
                    existing_ship_captain.email = kwargs.get('email') or user.email
                    updated_fields.append('email')
                if not existing_ship_captain.phone and kwargs.get('phone'):
                    existing_ship_captain.phone = kwargs.get('phone')
                    updated_fields.append('phone')
                if not existing_ship_captain.address and kwargs.get('address'):
                    existing_ship_captain.address = kwargs.get('address')
                    updated_fields.append('address')
                existing_ship_captain.save(update_fields=updated_fields)
                return existing_ship_captain, True

            license_number = (kwargs.get('license_number') or '').strip()
            if license_number:
                existing_captain = (
                    Captain.objects.select_related('user')
                    .filter(license_number__iexact=license_number)
                    .first()
                )
                if existing_captain:
                    if existing_captain.user is not None:
                        if getattr(existing_captain.user, 'is_pending_verification', False):
                            raise ValueError('Akun nahkoda untuk nomor lisensi ini sedang diproses verifikasi admin.')
                        raise ValueError('Akun resmi nahkoda untuk nomor lisensi ini sudah terdaftar.')
                    existing_captain.user = user
                    updated_fields = ['user']
                    if not existing_captain.email and (kwargs.get('email') or user.email):
                        existing_captain.email = kwargs.get('email') or user.email
                        updated_fields.append('email')
                    if not existing_captain.phone and kwargs.get('phone'):
                        existing_captain.phone = kwargs.get('phone')
                        updated_fields.append('phone')
                    if not existing_captain.address and kwargs.get('address'):
                        existing_captain.address = kwargs.get('address')
                        updated_fields.append('address')
                    existing_captain.save(update_fields=updated_fields)
                    if matched_ship and matched_ship.captain is None:
                        matched_ship.captain = existing_captain
                        matched_ship.save(update_fields=['captain'])
                    return existing_captain, True

            reg_email = (kwargs.get('email') or user.email or '').strip()
            existing_unlinked_captain = None
            if reg_email:
                existing_unlinked_captain = (
                    Captain.objects.filter(email__iexact=reg_email, user__isnull=True)
                    .first()
                )
            if existing_unlinked_captain:
                existing_unlinked_captain.user = user
                updated_fields = ['user']
                if not existing_unlinked_captain.phone and kwargs.get('phone'):
                    existing_unlinked_captain.phone = kwargs.get('phone')
                    updated_fields.append('phone')
                if not existing_unlinked_captain.address and kwargs.get('address'):
                    existing_unlinked_captain.address = kwargs.get('address')
                    updated_fields.append('address')
                existing_unlinked_captain.save(update_fields=updated_fields)
                if matched_ship and matched_ship.captain is None:
                    matched_ship.captain = existing_unlinked_captain
                    matched_ship.save(update_fields=['captain'])
                return existing_unlinked_captain, True

            owner = matched_ship.owner if matched_ship and matched_ship.owner else None
            if not owner:
                owner = Owner.objects.first()
            if not owner:
                owner = Owner.objects.create(
                    full_name=f"Pemilik {full_name or user.username}",
                    owner_type='individual',
                    email=user.email or '',
                )

            final_license = license_number or f"LIC-{uuid.uuid4().hex[:8].upper()}"

            captain = Captain.objects.create(
                user=user,
                owner=owner,
                full_name=full_name or user.username,
                license_number=final_license,
                contact_info=kwargs.get('contact_info', ''),
                email=kwargs.get('email', '') or user.email,
                phone=kwargs.get('phone', ''),
                address=kwargs.get('address', ''),
                years_of_experience=kwargs.get('years_of_experience', 0),
            )
            if matched_ship and matched_ship.captain is None:
                matched_ship.captain = captain
                matched_ship.save(update_fields=['captain'])
            if ship_code:
                return captain, True
            return captain, False
        return None, False

    def _build_profile_response(self, user, role: str, profile) -> dict:
        """Build profile response dict based on role."""
        if role == 'superadmin':
            res = {
                'type': 'superadmin',
                'full_name': profile.full_name if profile and profile.full_name else user.username,
                'email': profile.email if profile and profile.email else (user.email or ''),
                'phone': profile.phone if profile else '',
                'department': profile.department if profile else 'IT Governance',
                'position': profile.position if profile and profile.position else 'Super Administrator',
            }
        elif role == 'admin':
            res = {
                'type': 'admin',
                'full_name': profile.full_name if profile and profile.full_name else user.username,
                'email': profile.email if profile and profile.email else (user.email or ''),
                'phone': profile.phone if profile else '',
                'department': profile.department if profile else 'Operasional KKP',
                'position': profile.position if profile and profile.position else 'Staf Administrator',
            }
        elif role == 'regulator':
            res = {
                'type': 'regulator',
                'full_name': profile.full_name if profile and profile.full_name else user.username,
                'email': profile.email if profile and profile.email else (user.email or ''),
                'phone': profile.phone if profile else '',
                'department': profile.department if profile else 'Direktorat Pengawasan',
                'position': profile.position if profile else 'Pengawas Kuota Perikanan',
            }
        elif role == 'owner' and profile:
            res = {
                'id': profile.id,
                'owner_id': profile.id,
                'type': 'owner',
                'name': profile.full_name,
                'full_name': profile.full_name,
                'owner_type': getattr(profile, 'owner_type', ''),
                'contact_info': getattr(profile, 'contact_info', '') or '',
                'email': profile.email or '',
                'phone': profile.phone or '',
                'address': profile.address or '',
            }
        elif role == 'captain' and profile:
            res = {
                'type': 'captain',
                'name': profile.full_name,
                'full_name': profile.full_name,
                'license_number': profile.license_number,
                'contact_info': getattr(profile, 'contact_info', '') or '',
                'email': profile.email or '',
                'phone': profile.phone or '',
                'address': profile.address or '',
                'years_of_experience': profile.years_of_experience or 0,
            }
        else:
            res = {
                'type': 'user',
                'full_name': f"{user.first_name} {user.last_name}".strip() or user.username,
            }

        res['auto_lock_minutes'] = int(getattr(user, 'auto_lock_minutes', 0) or 0)
        return res

    def _build_superadmin_profile(self, user) -> dict:
        profile = getattr(user, 'admin_profile', None)
        return {
            'type': 'superadmin',
            'full_name': profile.full_name if profile and profile.full_name else user.username,
            'email': profile.email if profile and profile.email else (user.email or ''),
            'phone': profile.phone if profile else '',
            'department': profile.department if profile else 'IT Governance',
            'position': profile.position if profile and profile.position else 'Super Administrator',
        }

    def _build_admin_profile(self, user) -> dict:
        profile = getattr(user, 'admin_profile', None)
        return {
            'type': 'admin',
            'full_name': profile.full_name if profile and profile.full_name else user.username,
            'email': profile.email if profile and profile.email else (user.email or ''),
            'phone': profile.phone if profile else '',
            'department': profile.department if profile else 'Operasional KKP',
            'position': profile.position if profile and profile.position else 'Staf Administrator',
        }

    def _build_regulator_profile(self, user) -> dict:
        profile = getattr(user, 'admin_profile', None)
        return {
            'type': 'regulator',
            'full_name': profile.full_name if profile and profile.full_name else user.username,
            'email': profile.email if profile and profile.email else (user.email or ''),
            'phone': profile.phone if profile else '',
            'department': profile.department if profile else 'Direktorat Pengawasan',
            'position': profile.position if profile else 'Pengawas Kuota Perikanan',
        }

    def _build_captain_profile(self, user) -> dict:
        profile = getattr(user, 'captain', None)
        return {
            'type': 'captain',
            'name': profile.full_name if profile else user.username,
            'full_name': profile.full_name if profile else user.username,
            'license_number': profile.license_number if profile else '',
            'contact_info': (profile.contact_info or '') if profile else '',
            'email': (profile.email or user.email or '') if profile else (user.email or ''),
            'phone': (profile.phone or '') if profile else '',
            'address': (profile.address or '') if profile else '',
            'years_of_experience': (profile.years_of_experience or 0) if profile else 0,
        }

    def _build_owner_profile(self, user) -> dict:
        profile = getattr(user, 'owner', None)
        return {
            'id': profile.id if profile else None,
            'owner_id': profile.id if profile else None,
            'type': 'owner',
            'name': profile.full_name if profile else user.username,
            'full_name': profile.full_name if profile else user.username,
            'owner_type': profile.owner_type if profile else '',
            'contact_info': (profile.contact_info or '') if profile else '',
            'email': (profile.email or user.email or '') if profile else (user.email or ''),
            'phone': (profile.phone or '') if profile else '',
            'address': (profile.address or '') if profile else '',
        }

    def _build_default_profile(self, user) -> dict:
        return {
            'type': 'user',
            'full_name': f"{user.first_name} {user.last_name}".strip() or user.username,
            'email': user.email or '',
        }
