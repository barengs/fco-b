"""
Catch Views (Presentation Layer)
API Views untuk manajemen data tangkapan ikan dan PNBP predictions.
Facade yang menggunakan Application Layer untuk bisnis logic.
"""

from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, extend_schema_view

from .models import FishCatch, CatchDetail
from .serializers import FishCatchSerializer, CatchDetailSerializer, FishCatchWithDetailsSerializer
from .application.catch_csv_service import CatchCsvImportService, CatchCsvValidationError
from .presentation.permissions import IsCatchOwnerOrAdmin
from .presentation.views.pnbp_views import (
    predict_pnbp_future,
    get_pnbp_history,
    get_latest_pnbp_predictions,
    get_unified_chart_data,
)


@extend_schema_view(
    list=extend_schema(
        tags=['Fish Catches'],
        summary='Daftar semua laporan tangkapan',
        description='Mengambil daftar semua laporan tangkapan ikan',
    ),
    create=extend_schema(
        tags=['Fish Catches'],
        summary='Tambah laporan tangkapan baru',
    ),
    retrieve=extend_schema(
        tags=['Fish Catches'],
        summary='Detail laporan tangkapan',
    ),
    update=extend_schema(
        tags=['Fish Catches'],
        summary='Perbarui laporan tangkapan',
    ),
    partial_update=extend_schema(
        tags=['Fish Catches'],
        summary='Perbarui sebagian laporan tangkapan',
    ),
    destroy=extend_schema(
        tags=['Fish Catches'],
        summary='Hapus laporan tangkapan',
    ),
)
class FishCatchViewSet(viewsets.ModelViewSet):
    """
    ViewSet untuk mengelola laporan tangkapan ikan.
    """
    queryset = FishCatch._default_manager.all().order_by('-catch_date')
    serializer_class = FishCatchSerializer
    permission_classes = [permissions.IsAuthenticated, IsCatchOwnerOrAdmin]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not user or not user.is_authenticated:
            return qs.none()
        if getattr(user, 'role', '') in ('admin', 'superadmin', 'regulator') or user.is_staff or user.is_superuser:
            return qs
        user_owner = getattr(user, 'owner', None)
        if user_owner is not None:
            return qs.filter(ship__owner_id=user_owner.id)
        user_captain = getattr(user, 'captain', None)
        if user_captain is not None:
            return qs.filter(ship__captain_id=user_captain.id)
        return qs.none()

    def perform_create(self, serializer):
        serializer.save()


@extend_schema_view(
    list=extend_schema(
        tags=['Fish Catches'],
        summary='Daftar semua detail tangkapan',
        description='Mengambil daftar semua detail tangkapan ikan',
    ),
    create=extend_schema(
        tags=['Fish Catches'],
        summary='Tambah detail tangkapan baru',
    ),
    retrieve=extend_schema(
        tags=['Fish Catches'],
        summary='Detail detail tangkapan',
    ),
    update=extend_schema(
        tags=['Fish Catches'],
        summary='Perbarui detail tangkapan',
    ),
    partial_update=extend_schema(
        tags=['Fish Catches'],
        summary='Perbarui sebagian detail tangkapan',
    ),
    destroy=extend_schema(
        tags=['Fish Catches'],
        summary='Hapus detail tangkapan',
    ),
)
class CatchDetailViewSet(viewsets.ModelViewSet):
    """
    ViewSet untuk mengelola detail tangkapan ikan.
    """
    queryset = CatchDetail._default_manager.all()
    serializer_class = CatchDetailSerializer
    permission_classes = [permissions.IsAuthenticated, IsCatchOwnerOrAdmin]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not user or not user.is_authenticated:
            return qs.none()
        if getattr(user, 'role', '') in ('admin', 'superadmin', 'regulator') or user.is_staff or user.is_superuser:
            return qs
        user_owner = getattr(user, 'owner', None)
        if user_owner is not None:
            return qs.filter(fish_catch__ship__owner_id=user_owner.id)
        user_captain = getattr(user, 'captain', None)
        if user_captain is not None:
            return qs.filter(fish_catch__ship__captain_id=user_captain.id)
        return qs.none()


@extend_schema_view(
    list=extend_schema(
        tags=['Fish Catches'],
        summary='Daftar detail tangkapan lengkap dengan relasi',
        description='Mengambil daftar detail tangkapan ikan lengkap dengan informasi ikan, kapal, dan lokasi',
    ),
    create=extend_schema(
        tags=['Fish Catches'],
        summary='Tambah tangkapan lengkap beserta detail spesies',
        description='Membuat laporan tangkapan beserta detail multi-spesies dalam satu transaksi atomik',
    ),
    retrieve=extend_schema(
        tags=['Fish Catches'],
        summary='Detail lengkap tangkapan',
    ),
    update=extend_schema(
        tags=['Fish Catches'],
        summary='Perbarui tangkapan lengkap beserta detail',
    ),
    partial_update=extend_schema(
        tags=['Fish Catches'],
        summary='Perbarui sebagian tangkapan lengkap',
    ),
    destroy=extend_schema(
        tags=['Fish Catches'],
        summary='Hapus tangkapan lengkap',
    ),
)
class FishCatchWithDetailsViewSet(viewsets.ModelViewSet):
    """
    ViewSet untuk mengelola detail tangkapan ikan dengan data lengkap (relasi).
    """
    queryset = CatchDetail._default_manager.all().select_related('fish_catch', 'fish_catch__ship')
    serializer_class = FishCatchWithDetailsSerializer
    permission_classes = [permissions.IsAuthenticated, IsCatchOwnerOrAdmin]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not user or not user.is_authenticated:
            return qs.none()
        if getattr(user, 'role', '') in ('admin', 'superadmin', 'regulator') or user.is_staff or user.is_superuser:
            return qs
        user_owner = getattr(user, 'owner', None)
        if user_owner is not None:
            return qs.filter(fish_catch__ship__owner_id=user_owner.id)
        user_captain = getattr(user, 'captain', None)
        if user_captain is not None:
            return qs.filter(fish_catch__ship__captain_id=user_captain.id)
        return qs.none()

    @extend_schema(
        tags=['Fish Catches'],
        summary='Impor laporan tangkapan dari CSV',
        description='Mengimpor data laporan tangkapan ikan secara massal dari string CSV atau file upload'
    )
    @action(detail=False, methods=['post'], url_path='import_csv')
    def import_csv(self, request):
        """Import catch data from CSV content or file"""
        try:
            response_data = CatchCsvImportService.parse_and_import(
                csv_data=request.data.get('csv_data'),
                csv_file=request.FILES.get('csv_file'),
                dry_run=request.data.get('dry_run', False),
            )
            return Response(response_data)
        except CatchCsvValidationError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        tags=['Fish Catches'],
        summary='Unduh template CSV impor tangkapan',
        description='Mengunduh file template CSV resmi untuk format impor tangkapan'
    )
    @action(detail=False, methods=['get'], url_path='download_template', permission_classes=[permissions.AllowAny])
    def download_template(self, request):
        """Download CSV template for catch data import"""
        return CatchCsvImportService.generate_template()


__all__ = [
    'IsCatchOwnerOrAdmin',
    'FishCatchViewSet',
    'CatchDetailViewSet',
    'FishCatchWithDetailsViewSet',
    'predict_pnbp_future',
    'get_pnbp_history',
    'get_latest_pnbp_predictions',
    'get_unified_chart_data',
]
