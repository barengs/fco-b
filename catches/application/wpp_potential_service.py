"""
WPP Potential Application Service (Application Layer)
Orchestrates WPP popularity & CPUE potential forecasting via infrastructure ML predictor.
"""

from datetime import date
from typing import Any, Dict, List, Optional

from django.core.cache import cache
from django.db.models import Sum
from django.utils import timezone

from ..infrastructure.wpp_potential_predictor import WppPotentialPredictor


class WppPotentialService:
    """Application service coordinating WPP fishing potential forecasts."""

    def __init__(self, predictor: Optional[WppPotentialPredictor] = None):
        self._predictor = predictor or WppPotentialPredictor()

    def _build_cache_key(self, reference_date: Optional[date]) -> str:
        from regions.models import FishingArea
        from ships.models import Quota
        from ..models import CatchDetail

        ref = reference_date or timezone.localdate()
        detail_count = CatchDetail.objects.count()
        latest_detail = CatchDetail.objects.order_by('-id').values_list('id', flat=True).first() or 0
        area_count = FishingArea.objects.count()
        quota_rem = Quota.objects.aggregate(total=Sum('remaining_quota'))['total'] or 0
        return f"wpp_potential:{ref.isoformat()}:{detail_count}:{latest_detail}:{area_count}:{quota_rem}"

    def get_rankings(
        self, reference_date: Optional[date] = None
    ) -> List[Dict[str, Any]]:
        """Return ordered WPP potential rankings compatible with dashboard widgets."""
        return self.get_forecast_summary(reference_date=reference_date)["rankings"]

    def get_forecast_summary(
        self, reference_date: Optional[date] = None
    ) -> Dict[str, Any]:
        """Return full forecast payload including ML method, samples, and feature importances."""
        cache_key = self._build_cache_key(reference_date)
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

        forecast = self._predictor.run_forecast(reference_date=reference_date)
        rankings = forecast["rankings"]
        payload = {
            "status": "success",
            "prediction_method": forecast["method"],
            "training_samples": forecast["training_samples"],
            "feature_importances": forecast["feature_importances"],
            "top_recommendation": rankings[0] if rankings else None,
            "rankings": rankings,
        }
        cache.set(cache_key, payload, timeout=120)
        return payload
