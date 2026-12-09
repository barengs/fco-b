"""
Ship Dedicated Endpoints (Presentation Layer)
Standalone API views for registration verification and AI ship recommendations.
"""

from datetime import datetime, timedelta
from django.apps import apps
from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Sum, Count, Avg
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiParameter

from ...models import Ship
from ...serializers import AIRecommendationResponseSerializer

@extend_schema(
    tags=['Ships'],
    summary='Periksa registrasi kapal',
    description='Memeriksa apakah nomor registrasi kapal terdaftar dalam sistem',
    parameters=[
        OpenApiParameter(
            name='registration_number',
            description='Nomor registrasi kapal untuk diperiksa',
            required=True,
            type=str
        ),
    ],
    responses={
        200: {
            'type': 'object',
            'properties': {
                'exists': {'type': 'boolean'},
                'ship': {
                    'type': 'object',
                    'properties': {
                        'id': {'type': 'integer'},
                        'name': {'type': 'string'},
                        'registration_number': {'type': 'string'},
                        'owner': {'type': 'string'},
                        'captain': {'type': 'string', 'nullable': True},
                    }
                }
            }
        },
        404: {
            'type': 'object',
            'properties': {
                'exists': {'type': 'boolean', 'example': False},
                'message': {'type': 'string', 'example': 'Nomor registrasi tidak ditemukan'}
            }
        }
    }
)
@api_view(['GET'])
@permission_classes([AllowAny])
@throttle_classes([ScopedRateThrottle])
def check_ship_registration(request):
    """
    Endpoint untuk memeriksa apakah nomor registrasi kapal terdaftar
    beserta nama kapal serta status kepemilikan (owner) dan nahkoda (captain).
    """
    registration_number = (request.GET.get('registration_number') or '').strip()
    register_role = (request.GET.get('role') or 'owner').strip().lower()

    if not registration_number:
        return Response({
            'exists': False,
            'message': 'Masukkan nomor registrasi kapal.'
        }, status=400)

    ship = (
        Ship._default_manager.select_related('owner', 'owner__user', 'captain', 'captain__user')
        .filter(registration_number__iexact=registration_number)
        .first()
    )
    if not ship:
        return Response({
            'exists': False,
            'status': 'not_found',
            'message': 'Nomor registrasi kapal tidak ditemukan di sistem. Data kapal harus didaftarkan terlebih dahulu oleh Super Admin atau Staf Pelabuhan.'
        })

    has_owner = ship.owner is not None
    has_captain = ship.captain is not None
    owner_has_account = bool(ship.owner and getattr(ship.owner, 'user', None) is not None)
    captain_has_account = bool(ship.captain and ship.captain.user is not None)

    if register_role == 'captain':
        if captain_has_account:
            status_code_label = 'taken'
            message = 'Akun resmi nahkoda untuk kapal ini sudah aktif. Silakan masuk atau gunakan nomor registrasi milik Anda sendiri.'
        elif has_captain:
            status_code_label = 'unassigned'
            message = f'Kapal "{ship.name}" ditemukan. Setelah mendaftar, akun nahkoda akan berstatus Diproses menunggu konfirmasi Super Admin.'
        else:
            status_code_label = 'unassigned'
            message = f'Kapal "{ship.name}" ditemukan (belum memiliki nahkoda). Setelah mendaftar, akun akan berstatus Diproses menunggu konfirmasi Super Admin.'
    else:
        if owner_has_account:
            status_code_label = 'taken'
            message = 'Akun resmi pemilik kapal untuk nomor registrasi ini sudah aktif. Silakan masuk atau gunakan nomor registrasi milik Anda sendiri.'
        elif has_owner:
            status_code_label = 'unassigned'
            message = f'Kapal "{ship.name}" ditemukan. Setelah mendaftar, akun pemilik kapal akan berstatus Diproses menunggu konfirmasi Super Admin.'
        else:
            status_code_label = 'unassigned'
            message = f'Kapal "{ship.name}" ditemukan (belum memiliki pemilik kapal). Setelah mendaftar, akun akan berstatus Diproses menunggu konfirmasi Super Admin.'

    return Response({
        'exists': True,
        'status': status_code_label,
        'message': message,
        'ship': {
            'id': ship.id,
            'name': ship.name,
            'registration_number': ship.registration_number,
            'home_port': ship.home_port,
            'has_owner': has_owner,
            'has_captain': has_captain,
            'owner_has_account': owner_has_account,
            'captain_has_account': captain_has_account,
        }
    })


check_ship_registration.throttle_scope = 'ship_check'


@extend_schema(
    tags=['Ships'],
    summary='Cek status aktivasi akun nahkoda berdasarkan nomor lisensi',
    parameters=[
        OpenApiParameter(
            name='license_number',
            type=str,
            location=OpenApiParameter.QUERY,
            required=True,
            description='Nomor lisensi pelaut / buku pelaut nahkoda',
        )
    ],
    responses={200: dict, 400: dict},
)
@api_view(['GET'])
@permission_classes([AllowAny])
@throttle_classes([ScopedRateThrottle])
def check_captain_license(request):
    """
    Endpoint untuk memeriksa apakah profil nahkoda sudah terdaftar di sistem
    dan apakah akun login resminya sudah aktif.
    """
    from owners.models import Captain

    license_number = (request.GET.get('license_number') or '').strip()
    if not license_number:
        return Response({
            'exists': False,
            'message': 'Masukkan nomor lisensi atau buku pelaut.'
        }, status=400)

    captain = (
        Captain.objects.select_related('user', 'owner')
        .filter(license_number__iexact=license_number)
        .first()
    )
    if not captain:
        return Response({
            'exists': False,
            'status': 'available',
            'message': 'Nomor lisensi belum terdaftar di sistem dan akan dibuatkan profil baru.'
        })

    if captain.user is not None:
        is_pending = getattr(captain.user, 'is_pending_verification', False)
        return Response({
            'exists': True,
            'status': 'taken',
            'message': (
                'Akun nahkoda untuk nomor lisensi ini sedang diproses verifikasi admin.'
                if is_pending
                else 'Akun resmi nahkoda untuk nomor lisensi ini sudah aktif. Silakan masuk atau gunakan nomor lisensi milik Anda sendiri.'
            ),
            'captain': {
                'id': captain.id,
                'full_name': captain.full_name,
                'license_number': captain.license_number,
                'has_account': True,
            }
        })

    return Response({
        'exists': True,
        'status': 'unassigned',
        'message': 'Nomor lisensi terdaftar di sistem. Setelah mendaftar, status akun menjadi Diproses menunggu aktivasi admin.',
        'captain': {
            'id': captain.id,
            'full_name': captain.full_name,
            'license_number': captain.license_number,
            'years_of_experience': captain.years_of_experience,
            'has_account': False,
        }
    })


check_captain_license.throttle_scope = 'ship_check'


@extend_schema(
    tags=['Ships'],
    summary='Rekomendasi Kapal AI',
    description='''Mendapatkan rekomendasi kapal berdasarkan data historis penangkapan ikan.
    
Fitur:
- Analisis data penangkapan ikan historis
- Peringkat kapal berdasarkan tangkapan total dan jenis ikan
- Rekomendasi kapal terbaik berdasarkan lokasi dan musim
- Analisis tren penangkapan ikan''',
    parameters=[
        OpenApiParameter(
            name='time_period', 
            description='Periode waktu untuk analisis (dalam hari, default: 180)', 
            required=False, 
            type=int
        ),
        OpenApiParameter(
            name='fish_species', 
            description='ID spesies ikan (opsional, untuk rekomendasi spesifik berdasarkan jenis ikan)', 
            required=False, 
            type=int
        ),
        OpenApiParameter(
            name='top_n', 
            description='Jumlah kapal teratas untuk direkomendasikan (default: 5)', 
            required=False, 
            type=int
        ),
    ],
    responses={
        200: AIRecommendationResponseSerializer,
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
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def ai_ship_recommendations(request):
    """
    Endpoint AI untuk memberikan rekomendasi kapal berdasarkan data historis penangkapan ikan
    """
    try:
        time_period = max(1, min(int(request.query_params.get('time_period', 180)), 3650))
        top_n = max(1, min(int(request.query_params.get('top_n', 5)), 100))
    except (ValueError, TypeError):
        return Response({'error': 'Parameter time_period dan top_n harus berupa angka.'}, status=status.HTTP_400_BAD_REQUEST)
    fish_species_id = request.query_params.get('fish_species', None)

    end_date = datetime.now().date()
    start_date = end_date - timedelta(days=time_period)

    FishCatch = apps.get_model('catches', 'FishCatch')
    CatchDetail = apps.get_model('catches', 'CatchDetail')

    ships_with_catches = Ship._default_manager.filter(
        active=True,
        catch_reports__catch_date__gte=start_date,
        catch_reports__catch_date__lte=end_date
    ).distinct()

    user = request.user
    is_privileged = bool(
        user
        and (
            getattr(user, 'role', '') in ('admin', 'superadmin', 'regulator')
            or user.is_staff
            or user.is_superuser
        )
    )
    if not is_privileged:
        user_owner = getattr(user, 'owner', None)
        user_captain = getattr(user, 'captain', None)
        if user_owner is not None:
            ships_with_catches = ships_with_catches.filter(owner_id=user_owner.id)
        elif user_captain is not None:
            ships_with_catches = ships_with_catches.filter(captain_id=user_captain.id)
        else:
            ships_with_catches = ships_with_catches.none()

    if not ships_with_catches.exists():
        return Response({
            'error': f'Belum ada data tangkapan dalam {time_period} hari terakhir.'
        }, status=status.HTTP_404_NOT_FOUND)

    recommendations = []

    for ship in ships_with_catches:
        catch_reports = FishCatch.objects.filter(
            ship=ship,
            catch_date__gte=start_date,
            catch_date__lte=end_date
        )

        catch_details = CatchDetail.objects.filter(
            fish_catch__in=catch_reports
        )

        if fish_species_id:
            catch_details = catch_details.filter(fish_species_id=fish_species_id)

        stats = catch_details.aggregate(
            total_weight=Sum('quantity'),
            total_value=Sum('value'),
            avg_weight_per_trip=Avg('quantity')
        )

        total_weight = float(stats['total_weight'] or 0)
        total_value = float(stats['total_value'] or 0)
        avg_weight = float(stats['avg_weight_per_trip'] or 0)
        trip_count = catch_reports.count()

        if total_weight > 0:
            gt = float(getattr(ship, 'gross_tonnage', 0) or 50.0)
            score = (total_weight / (gt or 1)) * 0.6 + (trip_count * 10) * 0.4

            recommendations.append({
                'ship_id': ship.id,
                'ship_name': ship.name,
                'registration_number': ship.registration_number,
                'gross_tonnage': gt,
                'owner': str(ship.owner),
                'total_weight_kg': total_weight,
                'total_value_idr': total_value,
                'trip_count': trip_count,
                'score': round(score, 2),
            })

    recommendations.sort(key=lambda x: x['score'], reverse=True)
    top_recommendations = recommendations[:top_n]

    return Response({
        'time_period_days': time_period,
        'count': len(top_recommendations),
        'results': top_recommendations
    })
