"""
Authentication Application Service (Application Layer)
Orchestrates authentication logic: login, registration, logout, token management.
Delegates email notifications, profile management, and password reset to dedicated services.
"""

from typing import Any, Dict, Optional, Tuple
from django.contrib.auth import authenticate, get_user_model
from django.db import transaction
from django.utils import timezone

from ..infrastructure.token_service import TokenService
from .account_email_service import send_account_status_email
from .password_reset_service import PasswordResetService
from .profile_service import AuthProfileService

__all__ = ['AuthApplicationService', 'send_account_status_email']


class AuthApplicationService:
    """
    Application service for authentication.
    Orchestrates domain entities, application sub-services, and infrastructure services.
    """

    def __init__(self):
        self.User = get_user_model()
        self.token_service = TokenService()
        self.profile_service = AuthProfileService()
        self.password_reset_service = PasswordResetService(
            user_model=self.User,
            find_user_fn=self.find_user_by_identifier,
            revoke_sessions_fn=self.logout,
        )

    def _resolve_user_role_context(self, user) -> Dict[str, Any]:
        """Determine canonical user_as, role list, superadmin status, and permitted menus."""
        from admin_module.menu_catalog import (
            get_effective_user_role_names,
            get_user_permitted_menus,
            is_superadmin_user,
        )

        computed_roles = get_effective_user_role_names(user) or [getattr(user, 'role', 'user')]
        lowered_roles = {r.lower() for r in computed_roles if r}
        raw_role = (getattr(user, 'role', '') or '').lower()

        is_superadmin = is_superadmin_user(user, role_names=computed_roles)
        is_admin = not is_superadmin and (
            'admin' in lowered_roles or raw_role == 'admin' or user.is_staff
        )
        is_regulator = 'regulator' in lowered_roles or raw_role == 'regulator'
        is_owner = 'owner' in lowered_roles or (hasattr(user, 'owner') and user.owner is not None)
        is_captain = 'captain' in lowered_roles or (hasattr(user, 'captain') and user.captain is not None)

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

        if is_superadmin and 'superadmin' not in lowered_roles:
            computed_roles.insert(0, 'superadmin')

        permitted_menus = []
        try:
            permitted_menus = get_user_permitted_menus(
                user,
                role_names=computed_roles,
                is_superadmin=is_superadmin,
            )
        except Exception:
            permitted_menus = []

        return {
            'user_as': user_as,
            'roles': computed_roles,
            'is_superuser': bool(getattr(user, 'is_superuser', False) or is_superadmin),
            'menus': permitted_menus,
        }

    def get_user_menus(self, user) -> list:
        """Return latest permitted menus for authenticated profile sync."""
        return self._resolve_user_role_context(user)['menus']

    def get_role_avatar(self, role: str) -> Optional[Dict[str, Any]]:
        """Fetch default SVG avatar payload for a role from the database."""
        from ..models import RoleAvatar

        normalized = (role or '').strip().lower()
        if not normalized:
            return None
        avatar = RoleAvatar.objects.filter(role=normalized).first()
        if avatar is None:
            return None
        return {
            'role': avatar.role,
            'label': avatar.label,
            'bg_hex': avatar.bg_hex,
            'svg': avatar.svg_content,
        }

    def _create_login_response(self, user, remember_me: bool = True) -> Dict[str, Any]:
        """Build standard authenticated payload with tokens, roles, and profile."""
        from rest_framework.authtoken.models import Token

        token, _ = Token.objects.get_or_create(user=user)
        refresh_token = self.token_service.generate_token(user, remember_me=remember_me)
        role_ctx = self._resolve_user_role_context(user)

        return {
            'token': token.key,
            'refresh_token': refresh_token.token,
            'refresh_expires_at': refresh_token.expires_at.isoformat(),
            'remember_me': remember_me,
            'user_id': user.pk,
            'username': user.username,
            'user_as': role_ctx['user_as'],
            'roles': role_ctx['roles'],
            'is_superuser': role_ctx['is_superuser'],
            'auto_lock_minutes': int(getattr(user, 'auto_lock_minutes', 0) or 0),
            'profile': self.get_user_profile(user),
            'role_avatar': self.get_role_avatar(role_ctx['user_as']),
            'menus': role_ctx['menus'],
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
        fail_count = cache.get(fail_cache_key, 0) if clean_key else 0
        if clean_key and fail_count >= 5:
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
                cache.set(fail_cache_key, fail_count + 1, timeout=900)
            return None

        if clean_key and fail_count > 0:
            cache.delete(fail_cache_key)
        return self._create_login_response(user, remember_me=remember_me)

    def refresh_token(self, refresh_token_key: str) -> Dict[str, Any]:
        """Exchange valid refresh token for a fresh auth token and new refresh token."""
        from ..models import RefreshToken
        from rest_framework.authtoken.models import Token

        if not refresh_token_key:
            return {'success': False, 'error': 'Refresh token belum diisi.', 'status_code': 400}

        try:
            refresh_token = RefreshToken.objects.get(token=refresh_token_key)
            if refresh_token.is_revoked:
                return {
                    'success': False,
                    'error': 'Sesi Anda sudah tidak aktif. Silakan masuk kembali.',
                    'status_code': 401,
                }
            if refresh_token.expires_at < timezone.now():
                return {
                    'success': False,
                    'error': 'Sesi Anda sudah berakhir. Silakan masuk kembali.',
                    'status_code': 401,
                }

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
                'status_code': 200,
            }
        except RefreshToken.DoesNotExist:
            return {
                'success': False,
                'error': 'Refresh token tidak valid atau sudah tidak berlaku.',
                'status_code': 401,
            }

    def register(
        self,
        username: str,
        email: str,
        password: str,
        role: str,
        full_name: str,
        **profile_kwargs,
    ) -> Optional[Dict[str, Any]]:
        """Register a new user with role and profile."""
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
                    'role_avatar': self.get_role_avatar(user.role),
                }
        except ValueError as ve:
            return {'error_message': str(ve)}
        except Exception:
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
        return self.password_reset_service.request_password_reset(identifier)

    def verify_password_reset_otp(self, identifier: str, otp: str) -> Dict[str, Any]:
        """Verify the 6-digit OTP code."""
        return self.password_reset_service.verify_password_reset_otp(identifier, otp)

    def confirm_password_reset(
        self,
        identifier: str = '',
        new_password: str = '',
        confirm_password: str = '',
        otp: Optional[str] = None,
        reset_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Reset password after OTP or token verification."""
        return self.password_reset_service.confirm_password_reset(
            identifier=identifier,
            new_password=new_password,
            confirm_password=confirm_password,
            otp=otp,
            reset_token=reset_token,
        )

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
        return self.profile_service.get_user_profile(user)

    def update_user_profile(self, user, data: Dict[str, Any]) -> Dict[str, Any]:
        """Update the authenticated user's role-specific profile and preferences safely."""
        return self.profile_service.update_user_profile(user, data)

    def change_password(
        self,
        user,
        current_password: str,
        new_password: str,
    ) -> Tuple[bool, str]:
        """Verify current password and update to a new password for the authenticated user."""
        return self.password_reset_service.change_password(
            user=user,
            current_password=current_password,
            new_password=new_password,
        )

    def _create_user_profile(self, user, role: str, full_name: str, **kwargs) -> Tuple[Any, bool]:
        """Link to an existing pre-registered profile or create a new one."""
        return self.profile_service.create_user_profile(user, role, full_name, **kwargs)

    def _build_profile_response(self, user, role: str, profile) -> dict:
        """Build profile response dict based on role."""
        return self.profile_service.build_profile_response(user, role, profile)
