"""
Owner Views (Presentation Layer)
API Views untuk manajemen pemilik kapal dan nahkoda.
Menggunakan Application Layer untuk bisnis logic.
"""

from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, extend_schema_view

from .models import Owner, Captain
from .serializers import OwnerSerializer, CaptainSerializer
from .application.owner_service import OwnerApplicationService
from .application.account_status_service import (
    has_account_write_intent,
    is_superadmin_user,
    set_linked_account_status,
)
from admin_module.menu_catalog import check_configured_role_menu_permission
from admin_module.presentation.permissions import is_privileged_operator


def _is_privileged(user) -> bool:
    return is_privileged_operator(user)


class IsOwnerOrAdmin(permissions.BasePermission):
    """Hanya administrator/regulator (sesuai RoleMenu) atau pemilik akun terkait yang dapat mengakses/mengubah profil pemilik."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if _is_privileged(request.user):
            if request.method not in permissions.SAFE_METHODS:
                rbac_allowed = check_configured_role_menu_permission(
                    request.user, module_keys=['owners'], method=request.method
                )
                if rbac_allowed is False:
                    return False
            return True
        return request.method in permissions.SAFE_METHODS or request.method in ('PUT', 'PATCH')

    def has_object_permission(self, request, view, obj):
        if _is_privileged(request.user):
            return True
        user_owner = getattr(request.user, 'owner', None)
        return user_owner is not None and obj.id == user_owner.id


class IsCaptainOwnerOrAdmin(permissions.BasePermission):
    """Hanya administrator/regulator (sesuai RoleMenu), pemilik kapal terkait, atau nahkoda bersangkutan yang berhak mengakses."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method not in permissions.SAFE_METHODS:
            rbac_allowed = check_configured_role_menu_permission(
                request.user,
                module_keys=['captains'],
                url_paths=['/owner/captains'],
                method=request.method,
            )
            if rbac_allowed is False:
                return False
        if _is_privileged(request.user):
            return True
        if getattr(request.user, 'owner', None) is not None:
            return True
        return request.method in permissions.SAFE_METHODS or request.method in ('PUT', 'PATCH')

    def has_object_permission(self, request, view, obj):
        if _is_privileged(request.user):
            return True
        user_owner = getattr(request.user, 'owner', None)
        if user_owner is not None and obj.owner_id == user_owner.id:
            return True
        return obj.user_id == request.user.id


class AccountManagedViewSetMixin:
    """Enforces Super Admin privileges for inline account creation & status toggles."""

    def list(self, request, *args, **kwargs):
        if str(request.query_params.get("all", "")).lower() in ("true", "1"):
            queryset = self.filter_queryset(self.get_queryset())
            serializer = self.get_serializer(queryset, many=True)
            return Response(serializer.data)
        return super().list(request, *args, **kwargs)

    def _assert_superadmin_for_account_fields(self, request):
        if has_account_write_intent(request.data) and not is_superadmin_user(request.user):
            raise PermissionDenied(
                "Hanya Super Administrator yang berwenang membuat akun atau mengubah status akun."
            )

    def create(self, request, *args, **kwargs):
        self._assert_superadmin_for_account_fields(request)
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        self._assert_superadmin_for_account_fields(request)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        self._assert_superadmin_for_account_fields(request)
        return super().partial_update(request, *args, **kwargs)

    @action(detail=True, methods=["post"], url_path="account-status")
    def set_account_status(self, request, pk=None):
        """Activate or deactivate the login account associated with this record (SuperAdmin only)."""
        if not is_superadmin_user(request.user):
            raise PermissionDenied(
                "Hanya Super Administrator yang berwenang mengubah status akun."
            )

        raw_active = request.data.get("is_active")
        if raw_active is None:
            return Response(
                {"error": "Field is_active wajib diisi."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        next_active = (
            raw_active
            if isinstance(raw_active, bool)
            else str(raw_active).lower() in ("true", "1")
        )
        reason = (request.data.get("reason") or "").strip()

        instance = self.get_object()
        result = set_linked_account_status(instance, is_active=next_active, reason=reason)
        instance = self.get_queryset().get(pk=instance.pk)
        serialized = self.get_serializer(instance).data
        return Response(
            {
                "message": result["message"],
                "email_sent": result["email_sent"],
                "user_id": serialized.get("user_id"),
                "username": serialized.get("username"),
                "is_active": serialized.get("is_active"),
                "account_status": serialized.get("account_status"),
                "account_status_label": serialized.get("account_status_label"),
                "record": serialized,
            },
            status=status.HTTP_200_OK,
        )


@extend_schema_view(
    list=extend_schema(
        tags=['Owners'],
        summary='Daftar semua pemilik kapal',
        description='Mengambil daftar seluruh pemilik kapal (perorangan atau perusahaan)'
    ),
    create=extend_schema(
        tags=['Owners'],
        summary='Buat pemilik kapal baru',
        description='Menambahkan data pemilik kapal baru'
    ),
    retrieve=extend_schema(
        tags=['Owners'],
        summary='Ambil data pemilik kapal',
        description='Mengambil data pemilik kapal tertentu berdasarkan ID'
    ),
    update=extend_schema(
        tags=['Owners'],
        summary='Perbarui pemilik kapal',
        description='Memperbarui seluruh data pemilik kapal'
    ),
    partial_update=extend_schema(
        tags=['Owners'],
        summary='Perbarui sebagian pemilik kapal',
        description='Memperbarui sebagian data pemilik kapal'
    ),
    destroy=extend_schema(
        tags=['Owners'],
        summary='Hapus pemilik kapal',
        description='Menghapus data pemilik kapal'
    ),
)
class OwnerViewSet(AccountManagedViewSetMixin, viewsets.ModelViewSet):
    """
    ViewSet untuk mengelola pemilik kapal (perorangan atau perusahaan)
    """
    queryset = Owner.objects.select_related('user').prefetch_related('ships', 'captains').all()
    serializer_class = OwnerSerializer
    permission_classes = [IsOwnerOrAdmin]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.service = OwnerApplicationService()

    def get_queryset(self):
        qs = self.service.get_owners_queryset(
            search=self.request.query_params.get('search', None),
            account_status=self.request.query_params.get('account_status', None),
        )
        user = self.request.user
        if _is_privileged(user):
            return qs
        user_owner = getattr(user, 'owner', None)
        if user_owner is not None:
            return qs.filter(id=user_owner.id)
        return qs.none()


@extend_schema_view(
    list=extend_schema(
        tags=['Captains'],
        summary='Daftar semua nahkoda',
        description='Mengambil daftar semua nahkoda kapal'
    ),
    create=extend_schema(
        tags=['Captains'],
        summary='Buat nahkoda',
        description='Membuat nahkoda kapal baru'
    ),
    retrieve=extend_schema(
        tags=['Captains'],
        summary='Ambil nahkoda',
        description='Mengambil nahkoda tertentu berdasarkan ID'
    ),
    update=extend_schema(
        tags=['Captains'],
        summary='Perbarui nahkoda',
        description='Memperbarui nahkoda yang ada'
    ),
    partial_update=extend_schema(
        tags=['Captains'],
        summary='Perbarui sebagian nahkoda',
        description='Memperbarui sebagian nahkoda yang ada'
    ),
    destroy=extend_schema(
        tags=['Captains'],
        summary='Hapus nahkoda',
        description='Menghapus nahkoda'
    )
)
class CaptainViewSet(AccountManagedViewSetMixin, viewsets.ModelViewSet):
    """
    ViewSet untuk mengelola nahkoda kapal
    """
    queryset = Captain.objects.select_related('owner', 'user').prefetch_related('ships').all()
    serializer_class = CaptainSerializer
    permission_classes = [IsCaptainOwnerOrAdmin]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.service = OwnerApplicationService()

    def get_queryset(self):
        user = self.request.user
        qs = self.service.get_captains_queryset(
            user=user,
            owner_id=self.request.query_params.get('owner_id'),
            search=self.request.query_params.get('search'),
            account_status=self.request.query_params.get('account_status'),
        )
        if _is_privileged(user) or getattr(user, 'owner', None) is not None:
            return qs
        user_captain = getattr(user, 'captain', None)
        if user_captain is not None:
            return qs.filter(id=user_captain.id)
        return qs.filter(user=user)

    def perform_create(self, serializer):
        user = self.request.user
        if _is_privileged(user):
            serializer.save()
            return
        user_owner = getattr(user, 'owner', None)
        if user_owner is None:
            raise PermissionDenied(
                'Hanya pemilik kapal terdaftar atau administrator yang dapat menambahkan profil nahkoda.'
            )
        requested_owner = serializer.validated_data.get('owner')
        if requested_owner is not None and requested_owner.id != user_owner.id:
            raise PermissionDenied(
                'Anda hanya dapat mendaftarkan nahkoda ke armada milik Anda sendiri.'
            )
        serializer.save(owner=user_owner)

    def perform_update(self, serializer):
        user = self.request.user
        if _is_privileged(user):
            serializer.save()
            return
        user_owner = getattr(user, 'owner', None)
        requested_owner = serializer.validated_data.get('owner')
        if user_owner is not None:
            if requested_owner is not None and requested_owner.id != user_owner.id:
                raise PermissionDenied(
                    'Anda tidak dapat memindahkan nahkoda ke pemilik kapal lain.'
                )
            serializer.save(owner=user_owner)
            return
        if requested_owner is not None and requested_owner.id != serializer.instance.owner_id:
            raise PermissionDenied(
                'Nahkoda tidak dapat mengubah kepemilikan armadanya.'
            )
        serializer.save()
