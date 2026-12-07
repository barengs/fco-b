"""
Dashboard Permissions (Presentation Layer)
Role-based permission classes for Admin, Regulator, Owner, and Captain dashboards.
"""

from rest_framework import permissions


class IsAdminDashboardRole(permissions.BasePermission):
    """Hanya administrator, superadmin, atau superuser yang berhak melihat dashboard admin."""

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (getattr(user, 'role', '') in ('admin', 'superadmin') or user.is_staff or user.is_superuser)
        )


class IsRegulatorDashboardRole(permissions.BasePermission):
    """Hanya pengawas/regulator, admin, atau superadmin yang berhak melihat radar kepatuhan regulator."""

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (
                getattr(user, 'role', '') in ('regulator', 'admin', 'superadmin')
                or user.is_staff
                or user.is_superuser
            )
        )


class IsOwnerDashboardRole(permissions.BasePermission):
    """Hanya pemilik kapal (owner), admin, atau superadmin yang berhak melihat ringkasan armada pemilik."""

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (
                getattr(user, 'role', '') in ('owner', 'admin', 'superadmin')
                or user.is_staff
                or user.is_superuser
            )
        )


class IsCaptainDashboardRole(permissions.BasePermission):
    """Hanya nahkoda (captain), admin, atau superadmin yang berhak melihat dashboard operasional nahkoda."""

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (
                getattr(user, 'role', '') in ('captain', 'admin', 'superadmin')
                or user.is_staff
                or user.is_superuser
            )
        )


__all__ = [
    'IsAdminDashboardRole',
    'IsRegulatorDashboardRole',
    'IsOwnerDashboardRole',
    'IsCaptainDashboardRole',
]
