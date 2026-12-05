"""
WPP Potential Application Service (Application Layer)
Orchestrates WPP popularity & CPUE potential forecasting via infrastructure ML predictor.
"""

from datetime import date
from typing import Any, Dict, List, Optional

from ..infrastructure.wpp_potential_predictor import WppPotentialPredictor


class WppPotentialService:
    """Application service coordinating WPP fishing potential forecasts."""

    def __init__(self, predictor: Optional[WppPotentialPredictor] = None):
        self._predictor = predictor or WppPotentialPredictor()

    def get_rankings(
        self, reference_date: Optional[date] = None
    ) -> List[Dict[str, Any]]:
        """Return ordered WPP potential rankings compatible with dashboard widgets."""
        forecast = self._predictor.run_forecast(reference_date=reference_date)
        return forecast["rankings"]

    def get_forecast_summary(
        self, reference_date: Optional[date] = None
    ) -> Dict[str, Any]:
        """Return full forecast payload including ML method, samples, and feature importances."""
        forecast = self._predictor.run_forecast(reference_date=reference_date)
        rankings = forecast["rankings"]
        return {
            "status": "success",
            "prediction_method": forecast["method"],
            "training_samples": forecast["training_samples"],
            "feature_importances": forecast["feature_importances"],
            "top_recommendation": rankings[0] if rankings else None,
            "rankings": rankings,
        }
