"""
Admin Module Views (Clean Architecture Facade)
Re-exports permissions and ViewSets from admin_module.presentation for backward compatibility.
"""

from .presentation import (
    AdminUserViewSet,
    IsAdminRole,
    IsSuperAdminRole,
    MenuViewSet,
    RoleMenuViewSet,
    RoleViewSet,
    UserRoleViewSet,
)

__all__ = [
    'IsAdminRole',
    'IsSuperAdminRole',
    'RoleViewSet',
    'UserRoleViewSet',
    'MenuViewSet',
    'RoleMenuViewSet',
    'AdminUserViewSet',
]
