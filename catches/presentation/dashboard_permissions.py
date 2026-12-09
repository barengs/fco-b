"""
Dashboard Permissions (Presentation Layer)
Role-based + dynamic RBAC RoleMenu permission classes for Admin, Regulator,
Owner, and Captain dashboards.
"""

from rest_framework import permissions

from admin_module.menu_catalog import (
    check_configured_role_menu_permission,
    is_superadmin_user,
)


def _has_dashboard_access(request, allowed_roles, url_paths) -> bool:
    user = request.user
    if not (user and user.is_authenticated):
        return False
    if is_superadmin_user(user):
        return True

    user_role = (getattr(user, 'role', '') or '').strip().lower()
    has_base_role = user_role in allowed_roles or (
        'admin' in allowed_roles and bool(getattr(user, 'is_staff', False))
    )
    if not has_base_role:
        return False

    rbac_allowed = check_configured_role_menu_permission(
        user,
        url_paths=url_paths,
        method=request.method,
    )
    if rbac_allowed is False:
        return False
    return True


class IsAdminDashboardRole(permissions.BasePermission):
    """Hanya superadmin atau staf/admin dengan izin menu Beranda (/staff atau /admin)."""

    def has_permission(self, request, view):
        return _has_dashboard_access(
            request,
            allowed_roles=('admin', 'superadmin'),
            url_paths=('/staff', '/admin'),
        )


class IsRegulatorDashboardRole(permissions.BasePermission):
    """Hanya superadmin, pengawas/regulator, atau admin dengan izin menu Beranda Regulator (/regulator)."""

    def has_permission(self, request, view):
        return _has_dashboard_access(
            request,
            allowed_roles=('regulator', 'admin', 'superadmin'),
            url_paths=('/regulator',),
        )


class IsOwnerDashboardRole(permissions.BasePermission):
    """Hanya superadmin, pemilik kapal, atau admin dengan izin menu Beranda Pemilik (/owner)."""

    def has_permission(self, request, view):
        return _has_dashboard_access(
            request,
            allowed_roles=('owner', 'admin', 'superadmin'),
            url_paths=('/owner',),
        )


class IsCaptainDashboardRole(permissions.BasePermission):
    """Hanya superadmin, nahkoda, atau admin dengan izin menu Beranda Nahkoda (/captain)."""

    def has_permission(self, request, view):
        return _has_dashboard_access(
            request,
            allowed_roles=('captain', 'admin', 'superadmin'),
            url_paths=('/captain',),
        )


__all__ = [
    'IsAdminDashboardRole',
    'IsRegulatorDashboardRole',
    'IsOwnerDashboardRole',
    'IsCaptainDashboardRole',
]
