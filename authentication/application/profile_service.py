"""
Authentication Profile Service (Application Layer)
Handles role-specific profile provisioning, linking, serialization, and updates.
"""

from typing import Any, Dict, Optional, Tuple
import uuid
from django.db import transaction


_ADMIN_ROLE_DEFAULTS = {
    'superadmin': ('IT Governance', 'Super Administrator'),
    'admin': ('Operasional KKP', 'Staf Administrator'),
    'regulator': ('Direktorat Pengawasan', 'Pengawas Kuota Perikanan'),
}


class AuthProfileService:
    """Service for creating, linking, retrieving, and updating user profiles across roles."""

    @staticmethod
    def _backfill_missing_fields(instance, field_values: Dict[str, Any], initial_fields=()) -> list:
        """Populate empty fields on a pre-registered profile without overwriting existing values."""
        updated_fields = list(initial_fields)
        for field, value in field_values.items():
            if not getattr(instance, field, None) and value:
                setattr(instance, field, value)
                updated_fields.append(field)
        return updated_fields

    @staticmethod
    def _build_admin_style_profile(user, role: str, profile) -> Dict[str, Any]:
        default_dept, default_pos = _ADMIN_ROLE_DEFAULTS[role]
        return {
            'type': role,
            'full_name': profile.full_name if profile and profile.full_name else user.username,
            'email': profile.email if profile and profile.email else (user.email or ''),
            'phone': profile.phone if profile else '',
            'department': profile.department if profile else default_dept,
            'position': profile.position if profile and profile.position else default_pos,
        }

    @staticmethod
    def _build_owner_dict(user, profile, *, fallback_user_email: bool) -> Dict[str, Any]:
        email = (profile.email or (user.email if fallback_user_email else '') or '') if profile else (user.email or '')
        return {
            'id': profile.id if profile else None,
            'owner_id': profile.id if profile else None,
            'type': 'owner',
            'name': profile.full_name if profile else user.username,
            'full_name': profile.full_name if profile else user.username,
            'owner_type': getattr(profile, 'owner_type', '') if profile else '',
            'contact_info': (getattr(profile, 'contact_info', '') or '') if profile else '',
            'email': email,
            'phone': (profile.phone or '') if profile else '',
            'address': (profile.address or '') if profile else '',
        }

    @staticmethod
    def _build_captain_dict(user, profile, *, fallback_user_email: bool) -> Dict[str, Any]:
        email = (profile.email or (user.email if fallback_user_email else '') or '') if profile else (user.email or '')
        return {
            'id': profile.id if profile else None,
            'captain_id': profile.id if profile else None,
            'type': 'captain',
            'name': profile.full_name if profile else user.username,
            'full_name': profile.full_name if profile else user.username,
            'license_number': profile.license_number if profile else '',
            'contact_info': (getattr(profile, 'contact_info', '') or '') if profile else '',
            'email': email,
            'phone': (profile.phone or '') if profile else '',
            'address': (profile.address or '') if profile else '',
            'years_of_experience': (profile.years_of_experience or 0) if profile else 0,
        }

    @staticmethod
    def _build_default_dict(user, *, include_email: bool) -> Dict[str, Any]:
        res = {
            'type': 'user',
            'full_name': f"{user.first_name} {user.last_name}".strip() or user.username,
        }
        if include_email:
            res['email'] = user.email or ''
        return res

    def build_profile_response(self, user, role: str, profile) -> Dict[str, Any]:
        """Build profile response dict based on role (used during registration)."""
        if role in _ADMIN_ROLE_DEFAULTS:
            res = self._build_admin_style_profile(user, role, profile)
        elif role == 'owner' and profile:
            res = self._build_owner_dict(user, profile, fallback_user_email=False)
        elif role == 'captain' and profile:
            res = self._build_captain_dict(user, profile, fallback_user_email=False)
        else:
            res = self._build_default_dict(user, include_email=False)

        res['auto_lock_minutes'] = int(getattr(user, 'auto_lock_minutes', 0) or 0)
        return res

    def get_user_profile(self, user) -> Optional[Dict[str, Any]]:
        """Get user profile data based on role."""
        role = getattr(user, 'role', 'user')

        if role in _ADMIN_ROLE_DEFAULTS:
            profile_dict = self._build_admin_style_profile(
                user, role, getattr(user, 'admin_profile', None)
            )
        elif role == 'captain' and getattr(user, 'captain', None):
            profile_dict = self._build_captain_dict(
                user, getattr(user, 'captain', None), fallback_user_email=True
            )
        elif role == 'owner' and getattr(user, 'owner', None):
            profile_dict = self._build_owner_dict(
                user, getattr(user, 'owner', None), fallback_user_email=True
            )
        else:
            profile_dict = self._build_default_dict(user, include_email=True)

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
        return self.get_user_profile(user) or self._build_default_dict(user, include_email=True)

    def create_user_profile(self, user, role: str, full_name: str, **kwargs) -> Tuple[Any, bool]:
        """Link to an existing pre-registered profile or create a new one.
        Returns (profile, pending_verification).
        """
        if role == 'owner':
            return self._create_or_link_owner(user, full_name, **kwargs)
        if role == 'captain':
            return self._create_or_link_captain(user, full_name, **kwargs)
        return None, False

    def _create_or_link_owner(self, user, full_name: str, **kwargs) -> Tuple[Any, bool]:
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

            updated_fields = self._backfill_missing_fields(
                existing_owner,
                {
                    'email': kwargs.get('email') or user.email,
                    'phone': kwargs.get('phone'),
                    'address': kwargs.get('address'),
                },
            )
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
            updated_fields = self._backfill_missing_fields(
                existing_unlinked_owner,
                {
                    'phone': kwargs.get('phone'),
                    'address': kwargs.get('address'),
                    'contact_info': kwargs.get('contact_info'),
                },
            )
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

    def _create_or_link_captain(self, user, full_name: str, **kwargs) -> Tuple[Any, bool]:
        from owners.models import Captain, Owner
        from ships.models import Ship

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
            updated_fields = self._backfill_missing_fields(
                existing_ship_captain,
                {
                    'email': kwargs.get('email') or user.email,
                    'phone': kwargs.get('phone'),
                    'address': kwargs.get('address'),
                },
                initial_fields=('user',),
            )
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
                updated_fields = self._backfill_missing_fields(
                    existing_captain,
                    {
                        'email': kwargs.get('email') or user.email,
                        'phone': kwargs.get('phone'),
                        'address': kwargs.get('address'),
                    },
                    initial_fields=('user',),
                )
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
            updated_fields = self._backfill_missing_fields(
                existing_unlinked_captain,
                {
                    'phone': kwargs.get('phone'),
                    'address': kwargs.get('address'),
                },
                initial_fields=('user',),
            )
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
