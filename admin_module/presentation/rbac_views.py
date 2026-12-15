"""
Admin RBAC Views (Presentation Layer)
ViewSets for managing roles, user-role assignments, frontend menus, and role-menu permissions.
"""

from django.contrib.auth.models import Permission
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from owners.models import CustomUser
from ..menu_catalog import (
    cleanup_incompatible_role_menus,
    deduplicate_active_menus,
    ensure_canonical_menus_and_roles,
    is_menu_allowed_for_role,
)
from ..models import Menu, Role, RoleMenu, UserRole
from ..serializers import (
    MenuSerializer,
    RoleMenuSerializer,
    RoleSerializer,
    UserRoleSerializer,
)
from .permissions import IsSuperAdminRole


@extend_schema_view(
    list=extend_schema(
        tags=['Admin'],
        summary='Daftar semua peran',
        description='Mengambil daftar semua peran pengguna dalam sistem. Setiap peran dapat memiliki izin dan menu yang berbeda.',
    ),
    create=extend_schema(
        tags=['Admin'],
        summary='Buat peran baru',
        description='Membuat peran pengguna baru dalam sistem dengan nama dan deskripsi.',
    ),
    retrieve=extend_schema(
        tags=['Admin'],
        summary='Ambil peran',
        description='Mengambil peran tertentu berdasarkan ID.',
    ),
    update=extend_schema(
        tags=['Admin'],
        summary='Perbarui peran',
        description='Memperbarui peran yang ada dengan informasi baru.',
    ),
    partial_update=extend_schema(
        tags=['Admin'],
        summary='Perbarui sebagian peran',
        description='Memperbarui sebagian informasi peran yang ada.',
    ),
    destroy=extend_schema(
        tags=['Admin'],
        summary='Hapus peran',
        description='Menghapus peran dari sistem.',
    ),
)
class RoleViewSet(viewsets.ModelViewSet):
    """ViewSet for managing user roles"""

    queryset = Role.objects.all().order_by('id')  # type: ignore
    serializer_class = RoleSerializer
    permission_classes = [IsSuperAdminRole]

    @extend_schema(
        tags=['Admin'],
        summary='Tetapkan izin ke peran',
        description='Menetapkan izin tertentu ke peran pengguna.',
        request={
            'type': 'object',
            'properties': {
                'permission_id': {'type': 'integer', 'description': 'ID izin yang akan ditetapkan ke peran'}
            },
            'required': ['permission_id'],
        },
        responses={
            200: {
                'type': 'object',
                'properties': {
                    'message': {'type': 'string', 'description': 'Pesan sukses'}
                },
            },
            400: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Pesan kesalahan'}
                },
            },
            404: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Pesan kesalahan'}
                },
            },
        },
    )
    @action(detail=True, methods=['post'])
    def assign_permission(self, request, pk=None):
        """Assign a permission to a role"""
        role = self.get_object()
        permission_id = request.data.get('permission_id')

        if not permission_id:
            return Response({'error': 'Silakan pilih izin terlebih dahulu.'}, status=400)

        try:
            permission = Permission.objects.get(id=permission_id)
            role.permissions.add(permission)
            return Response({'message': 'Hak akses berhasil disimpan.'})
        except Permission.DoesNotExist:  # type: ignore
            return Response({'error': 'Data izin tidak ditemukan.'}, status=404)


@extend_schema_view(
    list=extend_schema(
        tags=['Admin'],
        summary='Daftar semua hubungan pengguna-peran',
        description='Mengambil daftar semua hubungan antara pengguna dan peran dalam sistem.',
    ),
    create=extend_schema(
        tags=['Admin'],
        summary='Buat hubungan pengguna-peran',
        description='Membuat hubungan baru antara pengguna dan peran.',
    ),
    retrieve=extend_schema(
        tags=['Admin'],
        summary='Ambil hubungan pengguna-peran',
        description='Mengambil hubungan pengguna-peran tertentu berdasarkan ID.',
    ),
    update=extend_schema(
        tags=['Admin'],
        summary='Perbarui hubungan pengguna-peran',
        description='Memperbarui hubungan pengguna-peran yang ada.',
    ),
    partial_update=extend_schema(
        tags=['Admin'],
        summary='Perbarui sebagian hubungan pengguna-peran',
        description='Memperbarui sebagian informasi hubungan pengguna-peran yang ada.',
    ),
    destroy=extend_schema(
        tags=['Admin'],
        summary='Hapus hubungan pengguna-peran',
        description='Menghapus hubungan pengguna-peran dari sistem.',
    ),
)
class UserRoleViewSet(viewsets.ModelViewSet):
    """ViewSet for managing user-role relationships"""

    queryset = UserRole.objects.select_related('user', 'role').order_by('id')  # type: ignore
    serializer_class = UserRoleSerializer
    permission_classes = [IsSuperAdminRole]

    @extend_schema(
        tags=['Admin'],
        summary='Tetapkan peran ke pengguna',
        description='Menetapkan peran tertentu ke pengguna.',
        request={
            'type': 'object',
            'properties': {
                'user_id': {'type': 'integer', 'description': 'ID pengguna yang akan diberi peran'},
                'role_id': {'type': 'integer', 'description': 'ID peran yang akan diberikan ke pengguna'},
            },
            'required': ['user_id', 'role_id'],
        },
        responses={
            200: {
                'type': 'object',
                'properties': {
                    'message': {'type': 'string', 'description': 'Pesan sukses'}
                },
            },
            400: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Pesan kesalahan'}
                },
            },
            404: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Pesan kesalahan'}
                },
            },
        },
    )
    @action(detail=False, methods=['post'])
    def assign_role(self, request):
        """Assign a role to a user"""
        user_id = request.data.get('user_id')
        role_id = request.data.get('role_id')

        if not user_id or not role_id:
            return Response({'error': 'Silakan pilih pengguna dan peran terlebih dahulu.'}, status=400)

        try:
            user = CustomUser.objects.get(id=user_id)  # type: ignore
            role = Role.objects.get(id=role_id)  # type: ignore

            if role.name.lower() == 'superadmin' and not IsSuperAdminRole().has_permission(request, self):
                return Response(
                    {'error': 'Maaf, hanya Super Administrator yang dapat menetapkan peran superadmin.'},
                    status=403,
                )

            user_role, created = UserRole.objects.get_or_create(user=user, role=role)  # type: ignore
            if created:
                return Response({'message': 'Peran pengguna berhasil ditetapkan.'})
            else:
                return Response({'message': 'Pengguna sudah memiliki peran ini.'})
        except CustomUser.DoesNotExist:  # type: ignore
            return Response({'error': 'Pengguna tidak ditemukan.'}, status=404)
        except Role.DoesNotExist:  # type: ignore
            return Response({'error': 'Peran tidak ditemukan.'}, status=404)


@extend_schema_view(
    list=extend_schema(
        tags=['Admin'],
        summary='Daftar semua menu',
        description='Mengambil daftar semua menu frontend yang aktif dalam sistem.',
    ),
    create=extend_schema(
        tags=['Admin'],
        summary='Buat menu',
        description='Membuat menu frontend baru.',
    ),
    retrieve=extend_schema(
        tags=['Admin'],
        summary='Ambil menu',
        description='Mengambil menu tertentu berdasarkan ID.',
    ),
    update=extend_schema(
        tags=['Admin'],
        summary='Perbarui menu',
        description='Memperbarui menu yang ada.',
    ),
    partial_update=extend_schema(
        tags=['Admin'],
        summary='Perbarui sebagian menu',
        description='Memperbarui sebagian informasi menu yang ada.',
    ),
    destroy=extend_schema(
        tags=['Admin'],
        summary='Hapus menu',
        description='Menghapus menu dari sistem.',
    ),
)
class MenuViewSet(viewsets.ModelViewSet):
    """ViewSet for managing frontend menus"""

    queryset = Menu.objects.filter(is_active=True).order_by('order', 'id')  # type: ignore
    serializer_class = MenuSerializer
    permission_classes = [IsSuperAdminRole]

    def list(self, request, *args, **kwargs):
        ensure_canonical_menus_and_roles()
        return super().list(request, *args, **kwargs)

    @action(detail=False, methods=['post'], url_path='sync-defaults')
    def sync_defaults(self, request):
        """Synchronize canonical frontend menus and merge duplicate URL rows."""
        merged = deduplicate_active_menus()
        counts = ensure_canonical_menus_and_roles()
        cleaned_incompatible = cleanup_incompatible_role_menus()
        return Response(
            {
                'message': 'Katalog menu kanonik berhasil disinkronkan.',
                'merged_duplicates': merged,
                'created_menus': counts['created_menus'],
                'created_roles': counts['created_roles'],
                'cleaned_incompatible_role_menus': cleaned_incompatible,
            }
        )


@extend_schema_view(
    list=extend_schema(
        tags=['Admin'],
        summary='Daftar semua hubungan peran-menu',
        description='Mengambil daftar semua hubungan antara peran dan menu dalam sistem.',
    ),
    create=extend_schema(
        tags=['Admin'],
        summary='Buat hubungan peran-menu',
        description='Membuat hubungan baru antara peran dan menu.',
    ),
    retrieve=extend_schema(
        tags=['Admin'],
        summary='Ambil hubungan peran-menu',
        description='Mengambil hubungan peran-menu tertentu berdasarkan ID.',
    ),
    update=extend_schema(
        tags=['Admin'],
        summary='Perbarui hubungan peran-menu',
        description='Memperbarui hubungan peran-menu yang ada.',
    ),
    partial_update=extend_schema(
        tags=['Admin'],
        summary='Perbarui sebagian hubungan peran-menu',
        description='Memperbarui sebagian informasi hubungan peran-menu yang ada.',
    ),
    destroy=extend_schema(
        tags=['Admin'],
        summary='Hapus hubungan peran-menu',
        description='Menghapus hubungan peran-menu dari sistem.',
    ),
)
class RoleMenuViewSet(viewsets.ModelViewSet):
    """ViewSet for managing role-menu relationships"""

    queryset = RoleMenu.objects.select_related('role', 'menu').order_by('role__name', 'menu__order', 'id')  # type: ignore
    serializer_class = RoleMenuSerializer
    permission_classes = [IsSuperAdminRole]

    def create(self, request, *args, **kwargs):
        return Response(
            {
                'error': (
                    'Gunakan endpoint /api/admin/role-menus/assign_menu/ '
                    'untuk menetapkan akses menu ke peran.'
                )
            },
            status=400,
        )

    def perform_update(self, serializer):
        instance = serializer.instance
        if instance is not None and not is_menu_allowed_for_role(
            instance.role.name, instance.menu.url
        ):
            raise ValidationError(
                {
                    'error': (
                        f"Menu '{instance.menu.name}' tidak dapat ditetapkan ke peran "
                        f"'{instance.role.name}' karena berada di luar cakupan akses peran tersebut."
                    )
                }
            )
        serializer.save()

    @extend_schema(
        tags=['Admin'],
        summary='Tetapkan menu ke peran',
        description='Menetapkan menu tertentu ke peran dengan izin akses yang dapat dikustomisasi.',
        request={
            'type': 'object',
            'properties': {
                'role_id': {'type': 'integer', 'description': 'ID peran yang akan diberi menu'},
                'menu_id': {'type': 'integer', 'description': 'ID menu yang akan diberikan ke peran'},
                'permissions': {
                    'type': 'object',
                    'description': 'Izin akses untuk menu (can_view, can_create, can_edit, can_delete)',
                    'properties': {
                        'can_view': {'type': 'boolean', 'description': 'Izin melihat menu'},
                        'can_create': {'type': 'boolean', 'description': 'Izin membuat data melalui menu'},
                        'can_edit': {'type': 'boolean', 'description': 'Izin mengedit data melalui menu'},
                        'can_delete': {'type': 'boolean', 'description': 'Izin menghapus data melalui menu'},
                    },
                },
            },
            'required': ['role_id', 'menu_id'],
        },
        responses={
            200: {
                'type': 'object',
                'properties': {
                    'message': {'type': 'string', 'description': 'Pesan sukses'}
                },
            },
            400: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Pesan kesalahan'}
                },
            },
            404: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Pesan kesalahan'}
                },
            },
        },
    )
    @action(detail=False, methods=['post'])
    def assign_menu(self, request):
        """Assign a menu to a role"""
        role_id = request.data.get('role_id')
        menu_id = request.data.get('menu_id')
        permissions = request.data.get('permissions', {})

        if not role_id or not menu_id:
            return Response({'error': 'Silakan pilih peran dan menu terlebih dahulu.'}, status=400)

        try:
            role = Role.objects.get(id=role_id)  # type: ignore
            menu = Menu.objects.get(id=menu_id)  # type: ignore

            if not is_menu_allowed_for_role(role.name, menu.url):
                return Response(
                    {
                        'error': (
                            f"Menu '{menu.name}' tidak dapat diberikan ke peran "
                            f"'{role.name}' karena berada di luar cakupan akses peran tersebut."
                        )
                    },
                    status=400,
                )

            role_menu, created = RoleMenu.objects.get_or_create(role=role, menu=menu)  # type: ignore

            # Update permissions safely using explicit CRUD field allowlist
            if isinstance(permissions, dict):
                for perm in ('can_view', 'can_create', 'can_edit', 'can_delete'):
                    if perm in permissions:
                        setattr(role_menu, perm, bool(permissions[perm]))

            role_menu.save()

            if created:
                return Response({'message': 'Akses menu berhasil ditambahkan.'})
            else:
                return Response({'message': 'Hak akses menu berhasil diperbarui.'})
        except Role.DoesNotExist:  # type: ignore
            return Response({'error': 'Peran tidak ditemukan.'}, status=404)
        except Menu.DoesNotExist:  # type: ignore
            return Response({'error': 'Menu tidak ditemukan.'}, status=404)
