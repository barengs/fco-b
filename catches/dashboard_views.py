"""
Dashboard Views (Presentation Layer)
Thin DRF API views for role-based dashboards and WPP potential forecast.
"""

import logging
from rest_framework.decorators import api_view, permission_classes
from rest_framework import permissions, status
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes

from .application.dashboard_service import (
    OwnerDashboardPermissionError,
    get_pnbp_monthly_series as _get_pnbp_monthly_series,
    get_wpp_potential_ranking as _get_wpp_potential_ranking,
    get_admin_dashboard_summary,
    get_regulator_dashboard_summary,
    get_owner_dashboard_summary,
    get_captain_dashboard_summary,
)
from .application.wpp_potential_service import WppPotentialService
from .presentation.dashboard_permissions import (
    IsAdminDashboardRole,
    IsRegulatorDashboardRole,
    IsOwnerDashboardRole,
    IsCaptainDashboardRole,
)

logger = logging.getLogger(__name__)


@extend_schema(
    tags=['Dashboard'],
    summary='Ringkasan Dashboard Administrator',
    description='Mengembalikan statistik agregat nasional, deret waktu grafik PNBP (aktual & prediksi AI), distribusi WPP, radar kuota kapal, dan status blockchain.'
)
@api_view(['GET'])
@permission_classes([IsAdminDashboardRole])
def admin_dashboard_summary(request):
    try:
        return Response(get_admin_dashboard_summary())
    except Exception:
        logger.exception("Gagal memuat ringkasan dashboard administrator")
        return Response(
            {'status': 'error', 'error': 'Gagal memuat ringkasan dashboard administrator.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@extend_schema(
    tags=['Dashboard'],
    summary='Ringkasan Dashboard Pengawas & Regulator',
    description='Mengembalikan statistik kepatuhan kuota nasional, radar kapal WPP, status timbangan IoT dermaga, dan ringkasan audit blockchain.'
)
@api_view(['GET'])
@permission_classes([IsRegulatorDashboardRole])
def regulator_dashboard_summary(request):
    try:
        return Response(get_regulator_dashboard_summary())
    except Exception:
        logger.exception("Gagal memuat ringkasan dashboard regulator")
        return Response(
            {'status': 'error', 'error': 'Gagal memuat ringkasan dashboard regulator.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@extend_schema(
    tags=['Dashboard'],
    summary='Ringkasan Dashboard Pemilik Kapal (Owner)',
    description='Mengembalikan statistik armada kapal milik pengguna yang sedang login, estimasi kewajiban PNBP, radar kepatuhan kuota armada, dan aktivitas penimbangan dermaga terkini.',
    parameters=[
        OpenApiParameter(name='owner_id', description='ID pemilik (opsional untuk override)', required=False, type=OpenApiTypes.INT)
    ]
)
@api_view(['GET'])
@permission_classes([IsOwnerDashboardRole])
def owner_dashboard_summary(request):
    try:
        owner_id = request.query_params.get('owner_id')
        return Response(get_owner_dashboard_summary(request.user, owner_id=owner_id))
    except OwnerDashboardPermissionError as exc:
        return Response({'status': 'error', 'error': str(exc)}, status=status.HTTP_403_FORBIDDEN)
    except Exception:
        logger.exception("Gagal memuat ringkasan dashboard pemilik kapal")
        return Response(
            {'status': 'error', 'error': 'Gagal memuat ringkasan dashboard pemilik kapal.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@extend_schema(
    tags=['Dashboard'],
    summary='Ringkasan Dashboard Nahkoda (Captain)',
    description='Mengembalikan informasi kapal yang dinahkodai pengguna, kuota penangkapan tahun berjalan, hasil timbangan dermaga terakhir, dan riwayat tangkapan tersegel.'
)
@api_view(['GET'])
@permission_classes([IsCaptainDashboardRole])
def captain_dashboard_summary(request):
    try:
        return Response(get_captain_dashboard_summary(request.user))
    except Exception:
        logger.exception("Gagal memuat ringkasan dashboard nahkoda")
        return Response(
            {'status': 'error', 'error': 'Gagal memuat ringkasan dashboard nahkoda.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@extend_schema(
    tags=['Dashboard'],
    summary='Prediksi Potensi Wilayah Penangkapan (WPP) Terbesar',
    description='Mengembalikan pemeringkatan 11 WPP NRI berdasarkan prediksi aktivitas kapal dan produktivitas tangkapan (CPUE) menggunakan RandomForestRegressor dengan fallback agregasi historis.'
)
@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def wpp_potential_forecast(request):
    try:
        return Response(WppPotentialService().get_forecast_summary())
    except Exception:
        logger.exception("Gagal memuat data potensi wilayah penangkapan")
        return Response(
            {'status': 'error', 'error': 'Gagal memuat data potensi wilayah penangkapan.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


__all__ = [
    '_get_pnbp_monthly_series',
    '_get_wpp_potential_ranking',
    'IsAdminDashboardRole',
    'IsRegulatorDashboardRole',
    'IsOwnerDashboardRole',
    'IsCaptainDashboardRole',
    'admin_dashboard_summary',
    'regulator_dashboard_summary',
    'owner_dashboard_summary',
    'captain_dashboard_summary',
    'wpp_potential_forecast',
]
