"""
Ship Permissions (Presentation Layer)
Anti-IDOR and authorization rules for vessel resources.
"""

from rest_framework import permissions

from admin_module.menu_catalog import check_configured_role_menu_permission


class IsShipOwnerOrAdmin(permissions.BasePermission):
    """
    Anti-IDOR & RBAC: Hanya pemilik sah kapal, nahkoda kapal, admin, atau regulator
    yang berwenang (dan diizinkan oleh RoleMenu bila dikonfigurasi) yang dapat mengakses/mengubah kapal.
    """

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method not in permissions.SAFE_METHODS:
            rbac_allowed = check_configured_role_menu_permission(
                request.user,
                module_keys=['ships'],
                url_paths=['/owner/fleet', '/regulator/audit'],
                method=request.method,
            )
            if rbac_allowed is False:
                return False
        return True

    def has_object_permission(self, request, view, obj):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if getattr(user, 'role', '') in ('admin', 'superadmin', 'regulator') or user.is_staff or user.is_superuser:
            return True
        user_owner = getattr(user, 'owner', None)
        if user_owner is not None and obj.owner_id == user_owner.id:
            return True
        if request.method in permissions.SAFE_METHODS:
            user_captain = getattr(user, 'captain', None)
            return user_captain is not None and obj.captain_id == user_captain.id
        return False
