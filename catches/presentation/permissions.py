"""
Catch Permissions (Presentation Layer)
Anti-IDOR and ownership security validation for fish catch records.
"""

from rest_framework import permissions

from admin_module.menu_catalog import check_configured_role_menu_permission


class IsCatchOwnerOrAdmin(permissions.BasePermission):
    """
    Anti-IDOR & RBAC: Hanya pemilik kapal, nahkoda kapal terkait, atau admin/regulator
    (sesuai RoleMenu bila dikonfigurasi) yang dapat mengakses/mengubah laporan tangkapan.
    """

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method not in permissions.SAFE_METHODS:
            allowed_modules = ['catches', 'scales'] if request.method == 'POST' else ['catches']
            rbac_allowed = check_configured_role_menu_permission(
                request.user,
                module_keys=allowed_modules,
                url_paths=['/owner/catches', '/captain/catches'],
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
        catch_obj = getattr(obj, 'fish_catch', obj)
        ship = getattr(catch_obj, 'ship', None)
        if not ship:
            return False
        user_owner = getattr(user, 'owner', None)
        user_captain = getattr(user, 'captain', None)
        if user_owner and ship.owner_id == user_owner.id:
            return True
        if user_captain and ship.captain_id == user_captain.id:
            return True
        return False
