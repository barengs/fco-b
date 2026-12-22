"""
Authentication Views (Presentation Layer)
Authentication views using application layer for business logic.
"""

import logging
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, extend_schema_view, OpenApiExample

security_logger = logging.getLogger('security.audit')

from .application.auth_service import AuthApplicationService
from .serializers import (
    UserRegistrationSerializer,
    AuthTokenSerializer,
    RefreshTokenInputSerializer,
    PasswordResetRequestSerializer,
    PasswordResetVerifySerializer,
    PasswordResetConfirmSerializer,
    ProfileUpdateSerializer,
    ChangePasswordSerializer,
)


class AuthViewSet(viewsets.ViewSet):
    """
    Authentication viewset for login, registration, refresh token, logout, and password reset.
    Delegates business logic to AuthApplicationService.
    """
    permission_classes = [permissions.AllowAny]
    throttle_scope = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.auth_service = AuthApplicationService()

    def get_throttles(self):
        if getattr(self, 'action', None) == 'login':
            self.throttle_scope = 'auth_login'
        elif getattr(self, 'action', None) in (
            'reset_password_request',
            'reset_password_verify',
            'reset_password_confirm',
            'reset_password',
        ):
            self.throttle_scope = 'auth_otp'
        else:
            self.throttle_scope = None
        return super().get_throttles()

    @extend_schema(
        tags=['Authentication'],
        summary='Login Pengguna',
        description='Authenticate user with username or ship registration number and password. Returns authentication token and user profile.',
        request=AuthTokenSerializer,
        responses={
            200: {
                'type': 'object',
                'properties': {
                    'token': {'type': 'string', 'description': 'Authentication token'},
                    'refresh_token': {'type': 'string', 'description': 'Refresh token for obtaining new authentication tokens'},
                    'user_id': {'type': 'integer', 'description': 'User ID'},
                    'username': {'type': 'string', 'description': 'Username'},
                    'user_as': {'type': 'string', 'description': 'Primary user role'},
                    'roles': {'type': 'array', 'items': {'type': 'string'}, 'description': 'List of user roles'},
                    'auto_lock_minutes': {'type': 'integer', 'description': 'User idle auto-lock duration in minutes (0 = disabled, 1-1440)'},
                    'profile': {'type': 'object', 'description': 'User profile data based on role'},
                }
            },
            400: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Error message'}
                }
            }
        }
    )
    @action(detail=False, methods=['post'], url_path='login')
    def login(self, request):
        serializer = AuthTokenSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

        username = serializer.validated_data['username']
        password = serializer.validated_data['password']
        remember_me = serializer.validated_data.get('remember_me', True)

        result = self.auth_service.login(
            username=username,
            password=password,
            request=request,
            remember_me=remember_me,
        )

        if result is None:
            client_ip = request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip() or request.META.get('REMOTE_ADDR', '')
            security_logger.warning("login_failed username=%s ip=%s", username, client_ip)
            return Response({'error': 'Username atau kata sandi belum sesuai, silakan coba lagi.'}, status=status.HTTP_400_BAD_REQUEST)

        if result.get('inactive_account'):
            return Response(
                {
                    'error': result['error'],
                    'error_code': result.get('error_code', 'account_inactive'),
                    'account_status': result.get('account_status', 'inactive'),
                    'username': result.get('username'),
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        client_app = (request.META.get('HTTP_X_CLIENT_APP') or '').strip().lower()
        if client_app == 'fishpro-mobile':
            primary_role = (result.get('user_as') or '').strip().lower()
            roles = [str(r).strip().lower() for r in (result.get('roles') or [])]
            if primary_role not in ('owner', 'captain') and not any(
                r in ('owner', 'captain') for r in roles
            ):
                role_label = primary_role or 'akun ini'
                security_logger.warning(
                    "mobile_login_blocked username=%s role=%s",
                    username,
                    role_label,
                )
                return Response(
                    {
                        'error': (
                            f'Akses untuk peran "{role_label}" hanya tersedia di Dashboard Web. '
                            'Aplikasi mobile khusus untuk Pemilik Kapal dan Nahkoda.'
                        ),
                        'error_code': 'mobile_role_forbidden',
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

        return Response(result, status=status.HTTP_200_OK)

    @extend_schema(
        tags=['Authentication'],
        summary='Register a new user',
        description='Register a new user with username, email, password, role, and profile information',
        request=UserRegistrationSerializer,
        examples=[
            OpenApiExample(
                'Contoh Registrasi Akun Pemilik Kapal',
                value={
                    'username': 'string',
                    'email': 'user@example.com',
                    'password': 'stringst',
                    'password_confirm': 'stringst',
                    'role': 'owner',
                    'full_name': 'string',
                    'contact_info': 'string',
                    'address': 'string',
                    'phone': 'string',
                    'ship_code': 'string',
                    'owner_type': 'individual'
                },
                request_only=True
            )
        ],
        responses={
            201: {
                'type': 'object',
                'properties': {
                    'token': {'type': 'string', 'description': 'Authentication token'},
                    'user_id': {'type': 'integer', 'description': 'User ID'},
                    'username': {'type': 'string', 'description': 'Username'},
                    'role': {'type': 'string', 'description': 'User role'},
                    'profile': {
                        'type': 'object',
                        'description': 'User profile data based on role',
                    }
                }
            },
            400: {
                'type': 'object',
                'properties': {
                    'error': {'type': 'string', 'description': 'Error message'}
                }
            }
        }
    )
    @action(detail=False, methods=['post'], url_path='register')
    def register(self, request):
        serializer = UserRegistrationSerializer(data=request.data)
        if serializer.is_valid():
            extra_data = {
                k: v for k, v in serializer.validated_data.items()
                if k not in ('username', 'email', 'password', 'password_confirm', 'role', 'full_name')
            }
            result = self.auth_service.register(
                username=serializer.validated_data['username'],
                email=serializer.validated_data['email'],
                password=serializer.validated_data['password'],
                role=serializer.validated_data.get('role', 'owner'),
                full_name=serializer.validated_data.get('full_name', ''),
                **extra_data
            )

            if result is None:
                return Response({'error': 'Pendaftaran belum berhasil. Pastikan semua data sudah diisi dengan benar ya.'}, status=status.HTTP_400_BAD_REQUEST)
            if isinstance(result, dict) and result.get('error_message'):
                return Response({'error': result['error_message']}, status=status.HTTP_400_BAD_REQUEST)

            return Response(result, status=status.HTTP_201_CREATED)
        return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        tags=['Authentication'],
        summary='Refresh Authentication Token',
        description='Memperbarui token otentikasi menggunakan refresh token yang masih valid.',
        request=RefreshTokenInputSerializer,
        responses={
            200: {
                'type': 'object',
                'properties': {
                    'token': {'type': 'string', 'description': 'Token otentikasi baru'},
                    'refresh_token': {'type': 'string', 'description': 'Refresh token baru'}
                }
            },
            400: {'type': 'object', 'properties': {'error': {'type': 'string'}}},
            401: {'type': 'object', 'properties': {'error': {'type': 'string'}}}
        }
    )
    @action(detail=False, methods=['post'], url_path='refresh')
    def refresh(self, request):
        serializer = RefreshTokenInputSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

        result = self.auth_service.refresh_token(serializer.validated_data['refresh_token'])
        if result.get('success'):
            return Response(result['data'], status=status.HTTP_200_OK)
        return Response({'error': result.get('error')}, status=result.get('status_code', status.HTTP_400_BAD_REQUEST))

    @extend_schema(
        tags=['Authentication'],
        summary='Logout Pengguna',
        description='Keluar dari sesi dengan menghapus token autentikasi aktif dan mencabut refresh token.',
        responses={
            200: {'type': 'object', 'properties': {'message': {'type': 'string'}}},
            500: {'type': 'object', 'properties': {'error': {'type': 'string'}}}
        }
    )
    @action(detail=False, methods=['post'], url_path='logout', permission_classes=[permissions.IsAuthenticated])
    def logout(self, request):
        success = self.auth_service.logout(request.user)
        if success:
            return Response({'message': 'Anda berhasil keluar dari akun.'}, status=status.HTTP_200_OK)
        return Response({'error': 'Gagal keluar dari sesi, silakan coba lagi beberapa saat lagi.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @extend_schema(
        tags=['Authentication'],
        summary='Minta Kode OTP Reset Kata Sandi',
        description='''Mengirim kode OTP verifikasi 6 digit ke email akun atau nomor registrasi kapal.
        Tahap 1 dari wizard Reset Password.''',
        request=PasswordResetRequestSerializer,
        responses={
            200: {
                'type': 'object',
                'properties': {
                    'success': {'type': 'boolean'},
                    'message': {'type': 'string'},
                    'identifier': {'type': 'string'},
                    'masked_email': {'type': 'string'},
                    'otp_preview': {'type': 'string', 'description': 'Kode OTP untuk pengujian langsung'}
                }
            },
            400: {'type': 'object', 'properties': {'error': {'type': 'string'}}}
        }
    )
    @action(detail=False, methods=['post'], url_path='reset-password/request')
    def reset_password_request(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

        result = self.auth_service.request_password_reset(serializer.validated_data['identifier'])
        if result.get('success'):
            return Response(result, status=status.HTTP_200_OK)
        return Response({'error': result.get('error')}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        tags=['Authentication'],
        summary='Verifikasi Kode OTP Reset Sandi',
        description='''Memverifikasi keabsahan kode OTP 6 digit yang dimasukkan pengguna.
        Tahap 2 dari wizard Reset Password.''',
        request=PasswordResetVerifySerializer,
        responses={
            200: {
                'type': 'object',
                'properties': {
                    'success': {'type': 'boolean'},
                    'message': {'type': 'string'},
                    'reset_token': {'type': 'string', 'description': 'Token sesi reset untuk konfirmasi sandi'}
                }
            },
            400: {'type': 'object', 'properties': {'error': {'type': 'string'}}}
        }
    )
    @action(detail=False, methods=['post'], url_path='reset-password/verify')
    def reset_password_verify(self, request):
        serializer = PasswordResetVerifySerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

        result = self.auth_service.verify_password_reset_otp(
            identifier=serializer.validated_data['identifier'],
            otp=serializer.validated_data['otp']
        )
        if result.get('success'):
            return Response(result, status=status.HTTP_200_OK)
        return Response({'error': result.get('error')}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        tags=['Authentication'],
        summary='Konfirmasi & Simpan Kata Sandi Baru',
        description='''Menetapkan kata sandi baru (minimal 8 karakter) setelah kode OTP terverifikasi.
        Tahap 3 dari wizard Reset Password.''',
        request=PasswordResetConfirmSerializer,
        responses={
            200: {
                'type': 'object',
                'properties': {
                    'success': {'type': 'boolean'},
                    'message': {'type': 'string'}
                }
            },
            400: {'type': 'object', 'properties': {'error': {'type': 'string'}}}
        }
    )
    @action(detail=False, methods=['post'], url_path='reset-password/confirm')
    def reset_password_confirm(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

        result = self.auth_service.confirm_password_reset(
            identifier=serializer.validated_data.get('identifier', ''),
            new_password=serializer.validated_data['new_password'],
            confirm_password=serializer.validated_data['confirm_password'],
            otp=serializer.validated_data.get('otp'),
            reset_token=serializer.validated_data.get('reset_token'),
        )
        if result.get('success'):
            return Response(result, status=status.HTTP_200_OK)
        return Response({'error': result.get('error')}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        tags=['Authentication'],
        summary='Reset Kata Sandi (Alur Langsung)',
        description='Reset kata sandi langsung dengan identifier, OTP/token, dan password baru dalam satu request.',
        request=PasswordResetConfirmSerializer,
        responses={
            200: {'type': 'object', 'properties': {'success': {'type': 'boolean'}, 'message': {'type': 'string'}}},
            400: {'type': 'object', 'properties': {'error': {'type': 'string'}}}
        }
    )
    @action(detail=False, methods=['post'], url_path='reset-password')
    def reset_password(self, request):
        return self.reset_password_confirm(request)

    @extend_schema(
        tags=['Authentication'],
        summary='Profil Pengguna Aktif',
        description='Mengambil atau memperbarui data profil pengguna yang sedang login sesuai perannya, termasuk preferensi kunci layar otomatis (`auto_lock_minutes`: 0-1440 menit).',
        request=ProfileUpdateSerializer,
    )
    @action(
        detail=False,
        methods=['get', 'patch'],
        url_path='profile',
        permission_classes=[permissions.IsAuthenticated],
    )
    def profile(self, request):
        if request.method == 'GET':
            profile_data = self.auth_service.get_user_profile(request.user)
            role_ctx = self.auth_service._resolve_user_role_context(request.user)
            return Response(
                {
                    'status': 'success',
                    'user_id': request.user.pk,
                    'username': request.user.username,
                    'email': request.user.email or '',
                    'role': role_ctx['user_as'],
                    'roles': role_ctx['roles'],
                    'is_superuser': role_ctx['is_superuser'],
                    'auto_lock_minutes': int(getattr(request.user, 'auto_lock_minutes', 0) or 0),
                    'profile': profile_data,
                    'role_avatar': self.auth_service.get_role_avatar(role_ctx['user_as']),
                    'menus': role_ctx['menus'],
                },
                status=status.HTTP_200_OK,
            )

        serializer = ProfileUpdateSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

        updated_profile = self.auth_service.update_user_profile(
            request.user, serializer.validated_data
        )
        role_ctx = self.auth_service._resolve_user_role_context(request.user)
        return Response(
            {
                'status': 'success',
                'message': 'Profil berhasil diperbarui.',
                'user_id': request.user.pk,
                'username': request.user.username,
                'email': request.user.email or '',
                'role': role_ctx['user_as'],
                'roles': role_ctx['roles'],
                'is_superuser': role_ctx['is_superuser'],
                'auto_lock_minutes': int(getattr(request.user, 'auto_lock_minutes', 0) or 0),
                'profile': updated_profile,
                'menus': role_ctx['menus'],
            },
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        tags=['Authentication'],
        summary='Ganti Kata Sandi',
        description='Mengubah kata sandi akun yang sedang login dengan verifikasi kata sandi lama.',
        request=ChangePasswordSerializer,
    )
    @action(
        detail=False,
        methods=['post'],
        url_path='change-password',
        permission_classes=[permissions.IsAuthenticated],
    )
    def change_password(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

        ok, message = self.auth_service.change_password(
            request.user,
            current_password=serializer.validated_data['current_password'],
            new_password=serializer.validated_data['new_password'],
        )
        if not ok:
            return Response({'error': message}, status=status.HTTP_400_BAD_REQUEST)

        return Response({'status': 'success', 'message': message}, status=status.HTTP_200_OK)
