"""
Views for Quota Prediction using selectable forecasting models (STL+CatBoost, TCN, LSTM)
paired with NSGA-III multi-objective quota optimization.
"""

from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework import status
from drf_spectacular.utils import extend_schema, OpenApiParameter

from ...application.quota_service import QuotaApplicationService
from ...serializers_quota import (
    QuotaPredictionInputSerializer,
    QuotaPredictionResponseSerializer,
    ManualQuotaInputSerializer,
    ManualQuotaResponseSerializer
)

_quota_service = QuotaApplicationService()


class PredictQuotaThrottle(UserRateThrottle):
    scope = 'predict_quota'


@extend_schema(
    tags=['Ships'],
    summary='Prediksi Kuota Kapal dengan STL+CatBoost, TCN, LSTM & NSGA-III',
    description='''Memprediksi kuota penangkapan ikan untuk kapal berdasarkan nomor registrasi 
    menggunakan pilihan model peramalan (STL+CatBoost, TCN, atau LSTM baseline) yang dioptimasi 
    dengan NSGA-III, serta mendukung mode komparasi 3 model sekaligus (`model_type="compare"`).
    
    Cara kerja:
    1. Tahap prediksi: STL+CatBoost (ML), TCN (DL), atau LSTM (baseline) memproyeksikan tren tangkapan
    2. Tahap optimasi: NSGA-III mengoptimasi hasil prediksi berdasarkan keberlanjutan, pemerataan, dan risiko overfishing
    
    Fitur:
    - Pilihan model `stl_catboost`, `tcn`, `lstm`, atau `compare`
    - Wajib memiliki minimal 3 bulan histori tangkapan nyata (0–2 bulan ditolak 400; 3–6 bulan cold-start tanpa holdout sintetis)
    - Metrik evaluasi temporal holdout (RMSE, MAE, MAPE, waktu latih) untuk >= 14 bulan riil
    - Rekomendasi kuota total dan bulanan berbasis NSGA-III''',
    request=QuotaPredictionInputSerializer,
    responses={
        200: QuotaPredictionResponseSerializer,
        400: {
            'type': 'object',
            'properties': {
                'error': {'type': 'string', 'description': 'Pesan kesalahan validasi'}
            }
        },
        404: {
            'type': 'object',
            'properties': {
                'error': {'type': 'string', 'description': 'Kapal tidak ditemukan'}
            }
        }
    }
)
@api_view(['POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([PredictQuotaThrottle])
def predict_ship_quota(request):
    """
    Endpoint untuk memprediksi kuota penangkapan ikan berdasarkan nomor registrasi kapal.
    Mendelegasikan orkestrasi ke QuotaApplicationService.
    """
    serializer = QuotaPredictionInputSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {'error': 'Data permintaan belum lengkap atau tidak sesuai.', 'details': serializer.errors},
            status=status.HTTP_400_BAD_REQUEST
        )

    validated_data = serializer.validated_data
    ship_registration_number = validated_data['ship_registration_number']  # type: ignore
    prediction_months = validated_data.get('prediction_months', 12)  # type: ignore
    epoch_level = validated_data.get('epoch_level', 5)  # type: ignore
    model_type = validated_data.get('model_type', 'stl_catboost')  # type: ignore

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
        from ...models import Ship
        user_owner = getattr(user, 'owner', None)
        user_captain = getattr(user, 'captain', None)
        target_ship = Ship._default_manager.filter(
            registration_number=ship_registration_number
        ).first()
        if target_ship is not None:
            owns_ship = user_owner is not None and target_ship.owner_id == user_owner.id
            captains_ship = user_captain is not None and target_ship.captain_id == user_captain.id
            if not (owns_ship or captains_ship):
                return Response(
                    {'error': 'Anda hanya dapat memeriksa prediksi kuota untuk kapal yang menjadi tanggung jawab Anda.'},
                    status=status.HTTP_403_FORBIDDEN,
                )
        elif user_owner is None and user_captain is None:
            return Response(
                {'error': 'Anda tidak memiliki akses untuk memprediksi kuota kapal.'},
                status=status.HTTP_403_FORBIDDEN,
            )

    result = _quota_service.predict_quota_for_ship(
        ship_registration_number=ship_registration_number,
        prediction_months=prediction_months,
        epoch_level=epoch_level,
        model_type=model_type,
    )

    if 'error' in result:
        return Response(
            {'error': result['error']},
            status=result.get('status_code', status.HTTP_400_BAD_REQUEST)
        )

    response_serializer = QuotaPredictionResponseSerializer(data=result['data'])
    if response_serializer.is_valid():
        return Response(response_serializer.validated_data)
    else:
        return Response(
            {'error': 'Format hasil prediksi kuota tidak valid.', 'details': response_serializer.errors},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@extend_schema(
    tags=['Ships'],
    summary='Input Kuota Manual oleh Regulator',
    description='''Fungsi khusus untuk regulator memasukkan kuota real secara manual untuk setiap kapal.
    Regulator dapat memilih kapal mana yang akan diberikan kuota dan memasukkan jumlah kuota per kapal.

    Cara kerja:
    1. Regulator memilih kapal berdasarkan nomor registrasi
    2. Memasukkan tahun kuota dan jumlah kuota dalam kg
    3. Sistem akan membuat atau mengupdate record kuota untuk kapal tersebut
    4. Kuota akan tersimpan dalam database dan dapat digunakan untuk tracking penangkapan

    Hanya user dengan role 'regulator' yang dapat mengakses endpoint ini.

    Contoh penggunaan:
    POST /ships/regulator/manual-quota/
    {
        "ship_registration_number": "ABC123",
        "year": 2024,
        "quota_amount": 1000.50
    }''',
    request=ManualQuotaInputSerializer,
    responses={
        200: ManualQuotaResponseSerializer,
        400: {
            'type': 'object',
            'properties': {
                'error': {'type': 'string', 'description': 'Pesan kesalahan validasi'}
            }
        },
        403: {
            'type': 'object',
            'properties': {
                'error': {'type': 'string', 'description': 'Akses ditolak - hanya untuk regulator'}
            }
        },
        404: {
            'type': 'object',
            'properties': {
                'error': {'type': 'string', 'description': 'Kapal tidak ditemukan'}
            }
        }
    }
)
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def regulator_manual_quota_input(request):
    """
    Endpoint khusus regulator untuk input kuota manual per kapal.
    Hanya regulator yang dapat mengakses endpoint ini.
    """
    # Check if user has regulator or admin role
    user_role = getattr(request.user, 'role', None)
    if user_role not in ['regulator', 'admin'] and not request.user.is_staff and not request.user.is_superuser:
        return Response(
            {'error': 'Akses ditolak. Fitur ini khusus untuk regulator atau administrator.'},
            status=status.HTTP_403_FORBIDDEN
        )

    # Validate input data
    serializer = ManualQuotaInputSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {'error': 'Data kuota belum lengkap atau tidak sesuai.', 'details': serializer.errors},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Extract validated data
    ship_registration_number = serializer.validated_data['ship_registration_number']
    year = serializer.validated_data['year']
    quota_amount = serializer.validated_data['quota_amount']

    result = _quota_service.assign_manual_quota(
        ship_registration_number=ship_registration_number,
        year=year,
        quota_amount=quota_amount
    )

    if 'error' in result:
        return Response(
            {'error': result['error']},
            status=result.get('status_code', status.HTTP_404_NOT_FOUND)
        )

    response_serializer = ManualQuotaResponseSerializer(data=result['data'])
    if response_serializer.is_valid():
        return Response(response_serializer.validated_data)
    else:
        return Response(response_serializer.errors, status=status.HTTP_500_INTERNAL_SERVER_ERROR)