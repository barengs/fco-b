"""
Admin User Views (Presentation Layer)
ViewSet for managing staff/admin/regulator registration and pending-account verification.
"""

import logging
from django.contrib.auth.hashers import make_password
from django.db.models import Q
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from owners.models import CustomUser
from ..serializers import (
    AdminRegistrationSerializer,
    AdminUserSerializer,
    AdminUserUpdateSerializer,
    RegulatorRegistrationResponseSerializer,
    RegulatorRegistrationSerializer,
)
from .permissions import IsAdminRole, IsSuperAdminRole

logger = logging.getLogger(__name__)


@extend_schema_view(
    list=extend_schema(
        tags=['Admin'],
        summary='Daftar semua pengguna admin',
        description='Mengambil daftar semua pengguna dengan peran admin dalam sistem.',
    ),
    retrieve=extend_schema(
        tags=['Admin'],
        summary='Detail pengguna admin',
        description='Mengambil informasi detail pengguna admin berdasarkan ID.',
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
                },
            },
        },
    ),
)
class AdminUserViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """ViewSet for managing superadmin, staff/admin, and regulator users"""

    queryset = CustomUser.objects.filter(
        Q(role__in=['superadmin', 'admin', 'regulator']) | Q(is_superuser=True)
    )  # type: ignore
    serializer_class = AdminUserSerializer
    permission_classes = [IsAdminRole]

    def get_permissions(self):
        if self.action in ('update', 'partial_update', 'destroy'):
            return [IsSuperAdminRole()]
        return super().get_permissions()

    def _revoke_tokens(self, target_user):
        from rest_framework.authtoken.models import Token

        Token.objects.filter(user=target_user).delete()
        try:
            from authentication.infrastructure.token_service import TokenService

            TokenService.revoke_user_tokens(target_user)
        except Exception:
            logger.debug("TokenService revoke skipped for user %s", target_user.pk)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()

        raw_active = request.data.get('is_active')
        if (
            instance.pk == request.user.pk
            and raw_active is not None
            and (
                raw_active is False
                or str(raw_active).strip().lower() in ('false', '0', 'no')
            )
        ):
            return Response(
                {'error': 'Tidak dapat menonaktifkan akun Anda sendiri.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = AdminUserUpdateSerializer(
            instance,
            data=request.data,
            partial=partial,
        )
        serializer.is_valid(raise_exception=True)
        updated_user = serializer.save()

        if not updated_user.is_active:
            self._revoke_tokens(updated_user)

        return Response(
            AdminUserSerializer(updated_user).data,
            status=status.HTTP_200_OK,
        )

    def partial_update(self, request, *args, **kwargs):
        kwargs['partial'] = True
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.pk == request.user.pk:
            return Response(
                {'error': 'Tidak dapat menghapus akun Anda sendiri.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        self._revoke_tokens(instance)
        instance.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def get_queryset(self):
        qs = CustomUser.objects.select_related('admin_profile').filter(
            Q(role__in=['superadmin', 'admin', 'regulator']) | Q(is_superuser=True)
        )
        role_param = (self.request.query_params.get('role') or '').strip().lower()
        if role_param in ('superadmin', 'super_admin', 'super-admin'):
            qs = qs.filter(Q(role='superadmin') | Q(is_superuser=True))
        elif role_param in ('admin', 'staff', 'staf'):
            qs = qs.filter(role='admin', is_superuser=False)
        elif role_param in ('regulator', 'pengawas'):
            qs = qs.filter(role='regulator')

        search = (self.request.query_params.get('search') or '').strip()
        if search:
            qs = qs.filter(
                Q(username__icontains=search)
                | Q(email__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(admin_profile__full_name__icontains=search)
                | Q(admin_profile__department__icontains=search)
                | Q(admin_profile__position__icontains=search)
                | Q(admin_profile__phone__icontains=search)
            )
        return qs.order_by('-date_joined', 'id')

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
                },
            },
            403: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Akses ditolak - hanya admin'}
                },
            },
        },
    )
    @action(detail=False, methods=['post'], permission_classes=[IsAdminRole])
    def register_regulator(self, request):
        """Register a new regulator user - Admin / SuperAdmin only"""
        if not IsAdminRole().has_permission(request, self):
            return Response(
                {'error': 'Maaf, hanya administrator yang dapat mendaftarkan akun regulator.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        username = request.data.get('username')
        email = request.data.get('email')
        password = request.data.get('password')
        full_name = request.data.get('full_name')
        phone = request.data.get('phone', '')
        department = request.data.get('department', 'Regulator')
        position = request.data.get('position', 'Regulator Kuota')

        if not all([username, email, password, full_name]):
            return Response(
                {'error': 'Mohon lengkapi username, email, kata sandi, dan nama lengkap.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if CustomUser.objects.filter(username=username).exists():
            return Response(
                {'error': f'Username {username} sudah dipakai.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if CustomUser.objects.filter(email=email).exists():
            return Response(
                {'error': f'Email {email} sudah terdaftar.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            user = CustomUser.objects.create(
                username=username,
                email=email,
                password=make_password(password),
                role='regulator',
                is_staff=False,
                is_superuser=False,
            )

            from ..models import AdminProfile, Role, UserRole

            AdminProfile.objects.create(
                user=user,
                full_name=full_name,
                email=email,
                phone=phone,
                department=department,
                position=position,
            )

            regulator_role = Role.objects.filter(name__iexact='regulator').first()
            if regulator_role:
                UserRole._default_manager.get_or_create(
                    user=user,
                    role=regulator_role,
                )

            return Response(
                {
                    'message': f'Akun regulator {full_name} berhasil didaftarkan.',
                    'user_id': user.id,
                    'username': user.username,
                    'role': user.role,
                    'full_name': full_name,
                    'email': email,
                },
                status=status.HTTP_201_CREATED,
            )

        except Exception:
            logger.exception("Gagal mendaftarkan regulator %s", username)
            return Response(
                {'error': 'Gagal mendaftarkan regulator, silakan coba lagi beberapa saat lagi.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @action(detail=False, methods=['get'], url_path='pending-accounts', permission_classes=[IsSuperAdminRole])
    def pending_accounts(self, request):
        """List owner/captain accounts awaiting verification or managed activation."""
        include_all = str(request.query_params.get('all', 'true')).lower() in ('true', '1')
        qs = (
            CustomUser.objects.filter(role__in=['owner', 'captain'])
            .select_related('owner', 'captain')
            .order_by('is_active', '-date_joined')
        )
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
        from authentication.application.account_email_service import send_account_status_email
        from authentication.infrastructure.token_service import TokenService
        from rest_framework.authtoken.models import Token

        target_user = CustomUser.objects.filter(pk=pk).first()
        if not target_user:
            return Response({'error': 'Pengguna tidak ditemukan.'}, status=status.HTTP_404_NOT_FOUND)

        if target_user.pk == request.user.pk:
            return Response(
                {'error': 'Tidak dapat menonaktifkan akun Anda sendiri.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if target_user.role == 'superadmin' and not IsSuperAdminRole().has_permission(request, self):
            return Response(
                {'error': 'Hanya Super Administrator yang dapat mengubah status akun superadmin.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        raw_active = request.data.get('is_active')
        if raw_active is None:
            return Response({'error': 'Field is_active wajib diisi.'}, status=status.HTTP_400_BAD_REQUEST)

        next_active = (
            bool(raw_active)
            if isinstance(raw_active, bool)
            else str(raw_active).lower() in ('true', '1')
        )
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
        return Response(
            {
                'message': f'Akun {target_user.username} berhasil {status_label}.',
                'user_id': target_user.id,
                'username': target_user.username,
                'is_active': target_user.is_active,
                'email_sent': email_sent,
            },
            status=status.HTTP_200_OK,
        )
