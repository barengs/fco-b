from rest_framework import serializers
from django.utils import timezone
from .models import Ship, Quota


class QuotaInfoSerializer(serializers.Serializer):
    """Serializer untuk menampilkan informasi kuota dalam response kapal"""
    year = serializers.IntegerField()
    total_quota = serializers.DecimalField(max_digits=15, decimal_places=2)
    remaining_quota = serializers.DecimalField(max_digits=15, decimal_places=2)
    used_quota = serializers.SerializerMethodField()
    quota_percentage = serializers.SerializerMethodField()

    def get_used_quota(self, obj):
        """Hitung kuota yang sudah digunakan"""
        return obj['total_quota'] - obj['remaining_quota']

    def get_quota_percentage(self, obj):
        """Hitung persentase kuota yang tersisa"""
        if obj['total_quota'] > 0:
            return round((obj['remaining_quota'] / obj['total_quota']) * 100, 2)
        return 0


class ShipSerializer(serializers.ModelSerializer):
    owner_name = serializers.ReadOnlyField(source='owner.full_name')
    captain_name = serializers.ReadOnlyField(source='captain.full_name')
    wpp_code = serializers.ReadOnlyField(source='wpp.code')
    wpp_name = serializers.ReadOnlyField(source='wpp.nama')
    current_year_quota = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Make owner field optional
        self.fields['owner'].required = False
        self.fields['owner'].allow_null = True

    def get_current_year_quota(self, obj):
        """Ambil data kuota untuk tahun berjalan"""
        current_year = timezone.localdate().year
        try:
            quota = obj.quotas.filter(year=current_year, is_active=True).first()
            if quota:
                return {
                    'year': quota.year,
                    'total_quota': quota.quota,
                    'remaining_quota': quota.remaining_quota,
                    'used_quota': quota.quota - quota.remaining_quota,
                    'quota_percentage': round((quota.remaining_quota / quota.quota) * 100, 2) if quota.quota > 0 else 0
                }
        except:
            pass
        return None

    def validate(self, attrs):
        captain = (
            attrs.get('captain')
            if 'captain' in attrs
            else (self.instance.captain if self.instance else None)
        )
        is_active = (
            attrs.get('active')
            if 'active' in attrs
            else (self.instance.active if self.instance else True)
        )
        year_built = (
            attrs.get('year_built')
            if 'year_built' in attrs
            else (self.instance.year_built if self.instance else None)
        )

        if year_built is not None:
            max_year = timezone.localdate().year + 1
            if year_built < 1900 or year_built > max_year:
                raise serializers.ValidationError({
                    'year_built': f'Tahun pembuatan kapal harus berada antara 1900 dan {max_year}.'
                })

        if captain is not None and is_active:
            conflict_qs = Ship.objects.filter(captain=captain, active=True)
            if self.instance is not None:
                conflict_qs = conflict_qs.exclude(pk=self.instance.pk)
            conflict_ship = conflict_qs.first()
            if conflict_ship is not None:
                raise serializers.ValidationError({
                    'captain': (
                        f"Nahkoda '{captain.full_name}' sudah bertugas di kapal aktif "
                        f"'{conflict_ship.name}' ({conflict_ship.registration_number}). "
                        "Pilih nahkoda yang belum bertugas di kapal lain."
                    )
                })
        return attrs

    class Meta:
        model = Ship
        fields = [
            'id', 'name', 'registration_number', 'owner', 'owner_name',
            'captain', 'captain_name', 'wpp', 'wpp_code', 'wpp_name',
            'length', 'width', 'gross_tonnage', 'year_built', 'home_port',
            'active', 'current_year_quota',
        ]


class QuotaSerializer(serializers.ModelSerializer):
    ship_name = serializers.ReadOnlyField(source='ship.name')
    
    def validate(self, attrs):
        captain = (
            attrs.get('captain')
            if 'captain' in attrs
            else (self.instance.captain if self.instance else None)
        )
        is_active = (
            attrs.get('active')
            if 'active' in attrs
            else (self.instance.active if self.instance else True)
        )
        year_built = (
            attrs.get('year_built')
            if 'year_built' in attrs
            else (self.instance.year_built if self.instance else None)
        )

        if year_built is not None:
            max_year = timezone.localdate().year + 1
            if year_built < 1900 or year_built > max_year:
                raise serializers.ValidationError({
                    'year_built': f'Tahun pembuatan kapal harus berada antara 1900 dan {max_year}.'
                })

        if captain is not None and is_active:
            conflict_qs = Ship.objects.filter(captain=captain, active=True)
            if self.instance is not None:
                conflict_qs = conflict_qs.exclude(pk=self.instance.pk)
            conflict_ship = conflict_qs.first()
            if conflict_ship is not None:
                raise serializers.ValidationError({
                    'captain': (
                        f"Nahkoda '{captain.full_name}' sudah bertugas di kapal aktif "
                        f"'{conflict_ship.name}' ({conflict_ship.registration_number}). "
                        "Pilih nahkoda yang belum bertugas di kapal lain."
                    )
                })
        return attrs

    class Meta:
        model = Quota
        fields = ['id', 'ship', 'ship_name', 'year', 'quota', 'remaining_quota', 'is_active']


class BestFishingLocationSerializer(serializers.Serializer):
    latitude = serializers.FloatField(allow_null=True)
    longitude = serializers.FloatField(allow_null=True)


class ShipRecommendationSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    registration_number = serializers.CharField()
    owner = serializers.CharField()
    captain = serializers.CharField(allow_null=True)
    total_catch = serializers.FloatField()
    average_catch = serializers.FloatField()
    catch_trend = serializers.CharField()
    catch_efficiency = serializers.FloatField()
    best_fishing_location = BestFishingLocationSerializer()
    best_fishing_months = serializers.ListField(child=serializers.CharField())


class AIRecommendationResponseSerializer(serializers.Serializer):
    top_ships = ShipRecommendationSerializer(many=True)
    analysis_period = serializers.CharField()
    recommendation_factors = serializers.CharField()
    total_ships_analyzed = serializers.IntegerField()