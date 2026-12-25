"""
Machine Learning Models for Quota Prediction (Clean Architecture Facade)
Forwarding imports to ships.infrastructure.ml to preserve full backward compatibility.
"""

from .infrastructure.ml import (
    LSTMNetwork,
    LSTMQuotaPredictor,
    STLCatBoostQuotaPredictor,
    TCNNetwork,
    TCNQuotaPredictor,
    NSGA3QuotaOptimizer,
    get_historical_catch_data,
    get_historical_catch_series,
    synthesize_seasonal_baseline,
    predict_and_optimize_quota,
    generate_quota_recommendation,
)

__all__ = [
    "LSTMNetwork",
    "LSTMQuotaPredictor",
    "STLCatBoostQuotaPredictor",
    "TCNNetwork",
    "TCNQuotaPredictor",
    "NSGA3QuotaOptimizer",
    "get_historical_catch_data",
    "get_historical_catch_series",
    "synthesize_seasonal_baseline",
    "predict_and_optimize_quota",
    "generate_quota_recommendation",
]
