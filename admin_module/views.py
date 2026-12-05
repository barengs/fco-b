import logging
from rest_framework import viewsets, permissions, status
from rest_framework.response import Response
from rest_framework.decorators import action
from django.contrib.auth.models import Permission
from .models import Role, UserRole, Menu, RoleMenu
from .serializers import (
    RoleSerializer, UserRoleSerializer, MenuSerializer, RoleMenuSerializer,
    AdminUserSerializer, AdminRegistrationSerializer,
    RegulatorRegistrationSerializer, RegulatorRegistrationResponseSerializer
)
from owners.models import CustomUser
from django.contrib.auth.hashers import make_password
from drf_spectacular.utils import extend_schema, extend_schema_view

logger = logging.getLogger(__name__)


class IsAdminRole(permissions.BasePermission):
    """Memastikan hanya akun dengan peran admin, superadmin, atau superuser yang dapat mengelola modul ini."""
    def has_permission(self, request, view):
        user = request.user
        return bool(
            user and
            user.is_authenticated and
            (getattr(user, 'role', '') in ('admin', 'superadmin') or user.is_staff or user.is_superuser)
        )


class IsSuperAdminRole(permissions.BasePermission):
    """Memastikan hanya akun terdaftar Super Administrator yang memiliki kewenangan tata kelola RBAC dan registrasi staf."""
    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        user_roles = []
        if hasattr(user, 'userrole_set'):
            user_roles = [ur.role.name for ur in user.userrole_set.all()]
        return bool(
            user.is_superuser or
            getattr(user, 'role', '') == 'superadmin' or
            'superadmin' in user_roles
        )


@extend_schema_view(
    list=extend_schema(
        tags=['Admin'],
        summary='Daftar semua peran',
        description='Mengambil daftar semua peran pengguna dalam sistem. Setiap peran dapat memiliki izin dan menu yang berbeda.'
    ),
    create=extend_schema(
        tags=['Admin'],
        summary='Buat peran baru',
        description='Membuat peran pengguna baru dalam sistem dengan nama dan deskripsi.'
    ),
    retrieve=extend_schema(
        tags=['Admin'],
        summary='Ambil peran',
        description='Mengambil peran tertentu berdasarkan ID.'
    ),
    update=extend_schema(
        tags=['Admin'],
        summary='Perbarui peran',
        description='Memperbarui peran yang ada dengan informasi baru.'
    ),
    partial_update=extend_schema(
        tags=['Admin'],
        summary='Perbarui sebagian peran',
        description='Memperbarui sebagian informasi peran yang ada.'
    ),
    destroy=extend_schema(
        tags=['Admin'],
        summary='Hapus peran',
        description='Menghapus peran dari sistem.'
    )
)
class RoleViewSet(viewsets.ModelViewSet):
    """ViewSet for managing user roles"""
    queryset = Role.objects.all()  # type: ignore
    serializer_class = RoleSerializer
    permission_classes = [IsAdminRole]
    
    @extend_schema(
        tags=['Admin'],
        summary='Tetapkan izin ke peran',
        description='Menetapkan izin tertentu ke peran pengguna.',
        request={
            'type': 'object',
            'properties': {
                'permission_id': {'type': 'integer', 'description': 'ID izin yang akan ditetapkan ke peran'}
            },
            'required': ['permission_id']
        },
        responses={
            200: {
                'type': 'object',
                'properties': {
                    'message': {'type': 'string', 'description': 'Pesan sukses'}
                }
            },
            400: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Pesan kesalahan'}
                }
            },
            404: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Pesan kesalahan'}
                }
            }
        }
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
        description='Mengambil daftar semua hubungan antara pengguna dan peran dalam sistem.'
    ),
    create=extend_schema(
        tags=['Admin'],
        summary='Buat hubungan pengguna-peran',
        description='Membuat hubungan baru antara pengguna dan peran.'
    ),
    retrieve=extend_schema(
        tags=['Admin'],
        summary='Ambil hubungan pengguna-peran',
        description='Mengambil hubungan pengguna-peran tertentu berdasarkan ID.'
    ),
    update=extend_schema(
        tags=['Admin'],
        summary='Perbarui hubungan pengguna-peran',
        description='Memperbarui hubungan pengguna-peran yang ada.'
    ),
    partial_update=extend_schema(
        tags=['Admin'],
        summary='Perbarui sebagian hubungan pengguna-peran',
        description='Memperbarui sebagian informasi hubungan pengguna-peran yang ada.'
    ),
    destroy=extend_schema(
        tags=['Admin'],
        summary='Hapus hubungan pengguna-peran',
        description='Menghapus hubungan pengguna-peran dari sistem.'
    )
)
class UserRoleViewSet(viewsets.ModelViewSet):
    """ViewSet for managing user-role relationships"""
    queryset = UserRole.objects.all()  # type: ignore
    serializer_class = UserRoleSerializer
    permission_classes = [IsAdminRole]
    
    @extend_schema(
        tags=['Admin'],
        summary='Tetapkan peran ke pengguna',
        description='Menetapkan peran tertentu ke pengguna.',
        request={
            'type': 'object',
            'properties': {
                'user_id': {'type': 'integer', 'description': 'ID pengguna yang akan diberi peran'},
                'role_id': {'type': 'integer', 'description': 'ID peran yang akan diberikan ke pengguna'}
            },
            'required': ['user_id', 'role_id']
        },
        responses={
            200: {
                'type': 'object',
                'properties': {
                    'message': {'type': 'string', 'description': 'Pesan sukses'}
                }
            },
            400: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Pesan kesalahan'}
                }
            },
            404: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Pesan kesalahan'}
                }
            }
        }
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
                return Response({'error': 'Maaf, hanya Super Administrator yang dapat menetapkan peran superadmin.'}, status=403)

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
        description='Mengambil daftar semua menu frontend yang aktif dalam sistem.'
    ),
    create=extend_schema(
        tags=['Admin'],
        summary='Buat menu',
        description='Membuat menu frontend baru.'
    ),
    retrieve=extend_schema(
        tags=['Admin'],
        summary='Ambil menu',
        description='Mengambil menu tertentu berdasarkan ID.'
    ),
    update=extend_schema(
        tags=['Admin'],
        summary='Perbarui menu',
        description='Memperbarui menu yang ada.'
    ),
    partial_update=extend_schema(
        tags=['Admin'],
        summary='Perbarui sebagian menu',
        description='Memperbarui sebagian informasi menu yang ada.'
    ),
    destroy=extend_schema(
        tags=['Admin'],
        summary='Hapus menu',
        description='Menghapus menu dari sistem.'
    )
)
class MenuViewSet(viewsets.ModelViewSet):
    """ViewSet for managing frontend menus"""
    queryset = Menu.objects.filter(is_active=True)  # type: ignore
    serializer_class = MenuSerializer
    permission_classes = [IsAdminRole]


@extend_schema_view(
    list=extend_schema(
        tags=['Admin'],
        summary='Daftar semua hubungan peran-menu',
        description='Mengambil daftar semua hubungan antara peran dan menu dalam sistem.'
    ),
    create=extend_schema(
        tags=['Admin'],
        summary='Buat hubungan peran-menu',
        description='Membuat hubungan baru antara peran dan menu.'
    ),
    retrieve=extend_schema(
        tags=['Admin'],
        summary='Ambil hubungan peran-menu',
        description='Mengambil hubungan peran-menu tertentu berdasarkan ID.'
    ),
    update=extend_schema(
        tags=['Admin'],
        summary='Perbarui hubungan peran-menu',
        description='Memperbarui hubungan peran-menu yang ada.'
    ),
    partial_update=extend_schema(
        tags=['Admin'],
        summary='Perbarui sebagian hubungan peran-menu',
        description='Memperbarui sebagian informasi hubungan peran-menu yang ada.'
    ),
    destroy=extend_schema(
        tags=['Admin'],
        summary='Hapus hubungan peran-menu',
        description='Menghapus hubungan peran-menu dari sistem.'
    )
)
class RoleMenuViewSet(viewsets.ModelViewSet):
    """ViewSet for managing role-menu relationships"""
    queryset = RoleMenu.objects.all()  # type: ignore
    serializer_class = RoleMenuSerializer
    permission_classes = [IsAdminRole]
    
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
                        'can_delete': {'type': 'boolean', 'description': 'Izin menghapus data melalui menu'}
                    }
                }
            },
            'required': ['role_id', 'menu_id']
        },
        responses={
            200: {
                'type': 'object',
                'properties': {
                    'message': {'type': 'string', 'description': 'Pesan sukses'}
                }
            },
            400: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Pesan kesalahan'}
                }
            },
            404: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Pesan kesalahan'}
                }
            }
        }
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
            
            role_menu, created = RoleMenu.objects.get_or_create(role=role, menu=menu)  # type: ignore
            
            # Update permissions
            for perm, value in permissions.items():
                if hasattr(role_menu, perm):
                    setattr(role_menu, perm, value)
            
            role_menu.save()
            
            if created:
                return Response({'message': 'Akses menu berhasil ditambahkan.'})
            else:
                return Response({'message': 'Hak akses menu berhasil diperbarui.'})
        except Role.DoesNotExist:  # type: ignore
            return Response({'error': 'Peran tidak ditemukan.'}, status=404)
        except Menu.DoesNotExist:  # type: ignore
            return Response({'error': 'Menu tidak ditemukan.'}, status=404)


@extend_schema_view(
    list=extend_schema(
        tags=['Admin'],
        summary='Daftar semua pengguna admin',
        description='Mengambil daftar semua pengguna dengan peran admin dalam sistem.'
    ),
    retrieve=extend_schema(
        tags=['Admin'],
        summary='Detail pengguna admin',
        description='Mengambil informasi detail pengguna admin berdasarkan ID.'
    ),
    register=extend_schema(
        tags=['Admin'],
        summary='Daftarkan admin baru',
        description='Mendaftarkan pengguna admin baru beserta profil admin dalam satu permintaan.',
        request=AdminRegistrationSerializer,
        responses={
            201: AdminUserSerializer,
            400: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Pesan kesalahan'}
                }
            }
        }
    )
)
class AdminUserViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for managing staff and admin users"""
    queryset = CustomUser.objects.filter(role__in=['admin', 'superadmin'])  # type: ignore
    serializer_class = AdminUserSerializer
    permission_classes = [IsAdminRole]
    
    def get_queryset(self):
        # Filter users who have 'admin' or 'superadmin' role
        return CustomUser.objects.filter(role__in=['admin', 'superadmin'])
    
    @action(detail=False, methods=['post'], permission_classes=[IsAdminRole])
    def register(self, request):
        """Register a new admin user with profile - Admin only"""
        serializer = AdminRegistrationSerializer(data=request.data)
        if serializer.is_valid():
            selected_role = serializer.validated_data.get('role')
            if (
                selected_role
                and getattr(selected_role, 'name', '').lower() == 'superadmin'
                and not IsSuperAdminRole().has_permission(request, self)
            ):
                return Response(
                    {'error': 'Maaf, hanya Super Administrator yang dapat mendaftarkan akun superadmin.'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            user = serializer.save()
            # Return the created user with profile
            response_serializer = AdminUserSerializer(user)
            return Response(response_serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        tags=['Admin'],
        summary='Daftarkan Regulator Baru',
        description='Admin dapat mendaftarkan pengguna baru dengan role regulator untuk mengelola kuota penangkapan ikan.',
        request=RegulatorRegistrationSerializer,
        responses={
            201: RegulatorRegistrationResponseSerializer,
            400: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Pesan kesalahan'}
                }
            },
            403: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Akses ditolak - hanya admin'}
                }
            }
        }
    )
    @action(detail=False, methods=['post'])
    def register_regulator(self, request):
        """Register a new regulator user - Admin only"""
        # Check if the requesting user is an admin
        if not request.user.is_authenticated or request.user.role != 'admin':
            return Response(
                {'error': 'Maaf, hanya administrator yang dapat mendaftarkan akun regulator.'},
                status=status.HTTP_403_FORBIDDEN
            )

        # Extract data from request
        username = request.data.get('username')
        email = request.data.get('email')
        password = request.data.get('password')
        full_name = request.data.get('full_name')
        phone = request.data.get('phone', '')
        department = request.data.get('department', 'Regulator')
        position = request.data.get('position', 'Regulator Kuota')

        # Validate required fields
        if not all([username, email, password, full_name]):
            return Response(
                {'error': 'Mohon lengkapi username, email, kata sandi, dan nama lengkap.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Check if username already exists
        if CustomUser.objects.filter(username=username).exists():
            return Response(
                {'error': f'Username {username} sudah dipakai.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Check if email already exists
        if CustomUser.objects.filter(email=email).exists():
            return Response(
                {'error': f'Email {email} sudah terdaftar.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            # Create the regulator user
            user = CustomUser.objects.create(
                username=username,
                email=email,
                password=make_password(password),
                role='regulator',
                is_staff=False,
                is_superuser=False
            )

            # Create admin profile for the regulator (since regulators need profile data)
            from .models import AdminProfile
            admin_profile = AdminProfile.objects.create(
                user=user,
                full_name=full_name,
                email=email,
                phone=phone,
                department=department,
                position=position
            )

            return Response({
                'message': f'Akun regulator {full_name} berhasil didaftarkan.',
                'user_id': user.id,
                'username': user.username,
                'role': user.role,
                'full_name': full_name,
                'email': email
            }, status=status.HTTP_201_CREATED)

        except Exception:
            logger.exception("Gagal mendaftarkan regulator %s", username)
            return Response(
                {'error': 'Gagal mendaftarkan regulator, silakan coba lagi beberapa saat lagi.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=False, methods=['get'], url_path='pending-accounts', permission_classes=[IsSuperAdminRole])
    def pending_accounts(self, request):
        """List owner/captain accounts awaiting verification or managed activation."""
        include_all = str(request.query_params.get('all', 'true')).lower() in ('true', '1')
        qs = CustomUser.objects.filter(role__in=['owner', 'captain']).select_related('owner', 'captain').order_by('is_active', '-date_joined')
        if not include_all:
            qs = qs.filter(is_active=False)

        results = []
        for u in qs:
            full_name = u.username
            detail = ''
            if u.role == 'owner' and getattr(u, 'owner', None):
                full_name = u.owner.full_name or u.username
                detail = u.owner.phone or u.owner.email or ''
            elif u.role == 'captain' and getattr(u, 'captain', None):
                full_name = u.captain.full_name or u.username
                detail = f"Lisensi: {u.captain.license_number}"

            if u.is_active:
                acc_status = 'active'
                acc_label = 'Aktif'
            elif getattr(u, 'is_pending_verification', False):
                acc_status = 'pending'
                acc_label = 'Diproses'
            else:
                acc_status = 'inactive'
                acc_label = 'Nonaktif'

            results.append({
                'id': u.id,
                'username': u.username,
                'email': u.email,
                'role': u.role,
                'full_name': full_name,
                'detail': detail,
                'is_active': u.is_active,
                'is_pending_verification': getattr(u, 'is_pending_verification', False),
                'account_status': acc_status,
                'account_status_label': acc_label,
                'date_joined': u.date_joined.isoformat() if u.date_joined else None,
            })

        return Response({'results': results}, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='set-active', permission_classes=[IsSuperAdminRole])
    def set_active(self, request, pk=None):
        """Activate or deactivate a user account and send an email notification."""
        from authentication.application.auth_service import send_account_status_email
        from authentication.infrastructure.token_service import TokenService
        from rest_framework.authtoken.models import Token

        target_user = CustomUser.objects.filter(pk=pk).first()
        if not target_user:
            return Response({'error': 'Pengguna tidak ditemukan.'}, status=status.HTTP_404_NOT_FOUND)

        if target_user.pk == request.user.pk:
            return Response({'error': 'Tidak dapat menonaktifkan akun Anda sendiri.'}, status=status.HTTP_400_BAD_REQUEST)

        if target_user.role == 'superadmin' and not IsSuperAdminRole().has_permission(request, self):
            return Response({'error': 'Hanya Super Administrator yang dapat mengubah status akun superadmin.'}, status=status.HTTP_403_FORBIDDEN)

        raw_active = request.data.get('is_active')
        if raw_active is None:
            return Response({'error': 'Field is_active wajib diisi.'}, status=status.HTTP_400_BAD_REQUEST)

        next_active = bool(raw_active) if isinstance(raw_active, bool) else str(raw_active).lower() in ('true', '1')
        reason = (request.data.get('reason') or '').strip()

        target_user.is_active = next_active
        target_user.is_pending_verification = False
        target_user.save(update_fields=['is_active', 'is_pending_verification'])

        if not next_active:
            Token.objects.filter(user=target_user).delete()
            TokenService.revoke_all_user_tokens(target_user)

        email_sent = send_account_status_email(
            recipient_email=target_user.email,
            username=target_user.username,
            is_active=next_active,
            reason=reason,
        )

        status_label = 'diaktifkan' if next_active else 'dinonaktifkan'
        return Response({
            'message': f'Akun {target_user.username} berhasil {status_label}.',
            'user_id': target_user.id,
            'username': target_user.username,
            'is_active': target_user.is_active,
            'email_sent': email_sent,
        }, status=status.HTTP_200_OK)
