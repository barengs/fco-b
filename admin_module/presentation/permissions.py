"""
Admin Module Permissions (Presentation Layer)
RBAC permission classes for admin and superadmin governance endpoints.
"""

from rest_framework import permissions

from ..menu_catalog import is_superadmin_user


def is_privileged_operator(user) -> bool:
    """True for authenticated admin, superadmin, regulator, staff, or superuser accounts."""
    raw_role = (getattr(user, 'role', '') or '').strip().lower()
    return bool(
        user
        and user.is_authenticated
        and (
            raw_role in ('admin', 'superadmin', 'super_admin', 'regulator')
            or user.is_staff
            or user.is_superuser
        )
    )


class IsAdminRole(permissions.BasePermission):
    """Memastikan hanya akun dengan peran admin, superadmin, atau superuser yang dapat mengelola modul ini."""

    def has_permission(self, request, view):
        user = request.user
        raw_role = (getattr(user, 'role', '') or '').strip().lower()
        return bool(
            user
            and user.is_authenticated
            and (
                raw_role in ('admin', 'superadmin', 'super_admin')
                or user.is_staff
                or user.is_superuser
            )
        )


class IsSuperAdminRole(permissions.BasePermission):
    """Memastikan hanya akun terdaftar Super Administrator yang memiliki kewenangan tata kelola RBAC."""

    def has_permission(self, request, view):
        return is_superadmin_user(request.user)
