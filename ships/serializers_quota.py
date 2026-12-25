from rest_framework import serializers


class QuotaPredictionInputSerializer(serializers.Serializer):
    MODEL_CHOICES = [
        ('stl_catboost', 'STL Decomposition + CatBoost (Machine Learning)'),
        ('tcn', 'Temporal Convolutional Network (Deep Learning)'),
        ('lstm', 'LSTM Baseline Existing'),
        ('compare', 'Komparasi 3 Model Sekaligus'),
    ]

    ship_registration_number = serializers.CharField(
        required=True,
        help_text="Nomor registrasi kapal untuk prediksi kuota"
    )
    prediction_months = serializers.IntegerField(
        required=False,
        default=12,
        min_value=6,
        max_value=12,
        help_text="Jumlah bulan untuk prediksi (6-12 bulan, default: 12)"
    )
    epoch_level = serializers.IntegerField(
        required=False,
        default=5,
        min_value=1,
        max_value=5,
        help_text="""Level iterasi/epoch untuk training model (1-5):
        1: 20% - cepat tapi kurang akurat
        2: 40% - sedang
        3: 60% - balance
        4: 80% - akurat
        5: 100% - maksimal akurat"""
    )
    model_type = serializers.ChoiceField(
        required=False,
        default='stl_catboost',
        choices=MODEL_CHOICES,
        help_text="Pilihan model peramalan tahap 1 sebelum optimasi NSGA-III"
    )


class LSTMQuotaPredictionSerializer(serializers.Serializer):
    date = serializers.DateField()
    predicted_value = serializers.FloatField()


class NSGA3OptimizedPredictionSerializer(serializers.Serializer):
    date = serializers.DateField()
    optimized_value = serializers.FloatField()


class ModelEvaluationMetricsSerializer(serializers.Serializer):
    rmse = serializers.FloatField()
    mae = serializers.FloatField()
    mape_pct = serializers.FloatField()
    eval_horizon = serializers.IntegerField()
    evaluation_mode = serializers.CharField()
    training_time_s = serializers.FloatField(required=False)
    nsga_fitness = serializers.FloatField(required=False)
    nsga_delta_pct = serializers.FloatField(required=False)


class ModelComparisonItemSerializer(serializers.Serializer):
    model = serializers.CharField()
    model_label = serializers.CharField()
    family = serializers.CharField()
    epoch_used = serializers.IntegerField()
    confidence = serializers.FloatField()
    training_time = serializers.CharField()
    training_time_s = serializers.FloatField()
    rmse = serializers.FloatField()
    mae = serializers.FloatField()
    mape_pct = serializers.FloatField()
    eval_horizon = serializers.IntegerField()
    evaluation_mode = serializers.CharField()
    predicted_total_quota = serializers.FloatField()
    recommended_quota = serializers.FloatField()
    recommended_monthly_quota = serializers.FloatField()
    nsga_delta_pct = serializers.FloatField()
    nsga_fitness = serializers.FloatField()
    predictions = LSTMQuotaPredictionSerializer(many=True)
    nsga_optimized = NSGA3OptimizedPredictionSerializer(many=True)


class QuotaPredictionResponseSerializer(serializers.Serializer):
    ship_registration_number = serializers.CharField()
    ship_name = serializers.CharField()
    model_type = serializers.CharField(required=False)
    model_label = serializers.CharField(required=False)
    best_model = serializers.CharField(required=False)
    epoch_level = serializers.IntegerField()
    epoch_used = serializers.IntegerField()
    confidence = serializers.FloatField()
    is_cold_start = serializers.BooleanField(required=False)
    historical_months_count = serializers.IntegerField(required=False)
    predictions = LSTMQuotaPredictionSerializer(many=True, required=False)
    lstm_predictions = LSTMQuotaPredictionSerializer(many=True)
    nsga_optimized = NSGA3OptimizedPredictionSerializer(many=True)
    predicted_total_quota = serializers.FloatField(required=False)
    recommended_quota = serializers.FloatField()
    recommended_monthly_quota = serializers.FloatField(required=False)
    training_time = serializers.CharField()
    evaluation_metrics = ModelEvaluationMetricsSerializer(required=False)
    comparison_results = ModelComparisonItemSerializer(many=True, required=False)


class ManualQuotaInputSerializer(serializers.Serializer):
    """Serializer for manual quota input by regulator"""
    ship_registration_number = serializers.CharField(
        required=True,
        max_length=100,
        help_text="Nomor registrasi kapal yang akan diberikan kuota (misalnya: ABC123)"
    )
    year = serializers.IntegerField(
        required=True,
        min_value=2020,
        max_value=2050,
        help_text="Tahun kuota (misalnya: 2024)"
    )
    quota_amount = serializers.DecimalField(
        max_digits=15,
        decimal_places=2,
        min_value=0,
        required=True,
        help_text="Jumlah kuota dalam kilogram (misalnya: 1000.50)"
    )

    def validate_ship_registration_number(self, value):
        """Validate that the ship exists"""
        from ships.models import Ship
        if not Ship.objects.filter(registration_number=value).exists():
            raise serializers.ValidationError(f"Kapal dengan nomor registrasi '{value}' tidak ditemukan.")
        return value


class ManualQuotaResponseSerializer(serializers.Serializer):
    """Response serializer for manual quota input"""
    ship_registration_number = serializers.CharField(
        help_text="Nomor registrasi kapal"
    )
    ship_name = serializers.CharField(
        help_text="Nama kapal"
    )
    year = serializers.IntegerField(
        help_text="Tahun kuota"
    )
    quota_amount = serializers.DecimalField(
        max_digits=15,
        decimal_places=2,
        help_text="Jumlah kuota yang dialokasikan (kg)"
    )
    remaining_quota = serializers.DecimalField(
        max_digits=15,
        decimal_places=2,
        help_text="Sisa kuota yang tersedia (kg)"
    )
    message = serializers.CharField(
        help_text="Pesan konfirmasi pendaftaran kuota"
    )
