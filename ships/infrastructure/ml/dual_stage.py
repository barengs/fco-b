"""
Dual-Stage Sequential Quota Optimization Pipeline
1. Stage 1 (Forecasting): Supports 3 selectable time-series predictors:
   - stl_catboost : STL Decomposition + CatBoost (Machine Learning)
   - tcn          : Temporal Convolutional Network (Deep Learning)
   - lstm         : NumPy LSTM Baseline (Existing)
   - compare      : Benchmarks all 3 models + NSGA-III side-by-side
2. Stage 2 (Prescriptive Optimization): NSGA-III multi-objective genetic algorithm
   balancing catch yield, environmental impact, fairness, and overfishing risk.
"""

from datetime import date, datetime
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple
import numpy as np

from .lstm_predictor import LSTMQuotaPredictor
from .stl_catboost_predictor import STLCatBoostQuotaPredictor
from .tcn_predictor import TCNQuotaPredictor
from .nsga3_optimizer import NSGA3QuotaOptimizer
from .data_generator import (
    get_historical_catch_series,
    synthesize_seasonal_baseline,
)

MODEL_META: Dict[str, Dict[str, str]] = {
    "stl_catboost": {
        "label": "STL + CatBoost",
        "family": "Machine Learning",
    },
    "tcn": {
        "label": "TCN (Temporal Convolutional Network)",
        "family": "Deep Learning",
    },
    "lstm": {
        "label": "LSTM (Baseline Existing)",
        "family": "Deep Learning (Baseline)",
    },
}

SUPPORTED_MODELS = ("stl_catboost", "tcn", "lstm")


def _compute_error_metrics(y_true: Sequence[float], y_pred: Sequence[float]) -> Dict[str, float]:
    yt = np.asarray(list(y_true), dtype=float)
    yp = np.asarray(list(y_pred), dtype=float)
    if len(yt) == 0 or len(yt) != len(yp):
        return {"rmse": 0.0, "mae": 0.0, "mape_pct": 0.0}
    err = yp - yt
    rmse = float(np.sqrt(np.mean(err ** 2)))
    mae = float(np.mean(np.abs(err)))
    denom = np.where(np.abs(yt) > 1e-8, np.abs(yt), 1.0)
    mape = float(np.mean(np.abs(err) / denom) * 100.0)
    return {
        "rmse": round(rmse, 2),
        "mae": round(mae, 2),
        "mape_pct": round(mape, 2),
    }


def _create_predictor(model_key: str):
    if model_key == "stl_catboost":
        return STLCatBoostQuotaPredictor(lookback_months=6, random_seed=42)
    if model_key == "tcn":
        return TCNQuotaPredictor(lookback_months=6, random_seed=42)
    if model_key == "lstm":
        return LSTMQuotaPredictor(lookback_months=6, hidden_size=32)
    raise ValueError(f"Model prediksi tidak dikenali: {model_key}")


def _fit_predictor(predictor: Any, model_key: str, series: Sequence[float], epoch_level: int, start_month: int) -> Dict[str, Any]:
    if model_key in ("stl_catboost", "tcn"):
        return predictor.fit(series, epoch_level=epoch_level, start_month=start_month)
    return predictor.fit(series, epoch_level=epoch_level)


def _evaluate_model_holdout(
    model_key: str,
    series: List[float],
    epoch_level: int,
    start_month: int,
) -> Dict[str, Any]:
    """
    Evaluate out-of-sample RMSE, MAE, MAPE on the chronological holdout tail
    when the series has sufficient observations (>= 14 months).
    """
    n = len(series)
    eval_horizon = min(6, max(3, n // 5))
    if n - eval_horizon < 8:
        return {
            "rmse": 0.0,
            "mae": 0.0,
            "mape_pct": 0.0,
            "eval_horizon": 0,
            "evaluation_mode": "insufficient_for_holdout",
        }

    train_split = series[:-eval_horizon]
    val_split = series[-eval_horizon:]
    eval_predictor = _create_predictor(model_key)
    fit_res = _fit_predictor(eval_predictor, model_key, train_split, epoch_level, start_month)
    if not fit_res.get("trained") and fit_res.get("method") not in SUPPORTED_MODELS:
        return {
            "rmse": 0.0,
            "mae": 0.0,
            "mape_pct": 0.0,
            "eval_horizon": 0,
            "evaluation_mode": "fallback",
        }

    val_preds = eval_predictor.predict(train_split, steps=eval_horizon)
    metrics = _compute_error_metrics(val_split, val_preds)
    metrics["eval_horizon"] = eval_horizon
    metrics["evaluation_mode"] = "temporal_holdout"
    return metrics


def _add_months(year: int, month: int, delta: int) -> date:
    total = (year * 12 + (month - 1)) + delta
    return date(total // 12, (total % 12) + 1, 1)


def _run_single_pipeline(
    model_key: str,
    series: List[float],
    prediction_months: int,
    epoch_level: int,
    start_month: int,
    anchor_year: int,
    anchor_month: int,
    skip_holdout: bool = False,
) -> Dict[str, Any]:
    if skip_holdout:
        eval_metrics = {
            "rmse": 0.0,
            "mae": 0.0,
            "mape_pct": 0.0,
            "eval_horizon": 0,
            "evaluation_mode": "cold_start_no_holdout",
        }
    else:
        eval_metrics = _evaluate_model_holdout(
            model_key=model_key,
            series=series,
            epoch_level=epoch_level,
            start_month=start_month,
        )

    t0 = time.perf_counter()
    predictor = _create_predictor(model_key)
    fit_result = _fit_predictor(predictor, model_key, series, epoch_level, start_month)

    if fit_result.get("method") not in SUPPORTED_MODELS:
        return {"error": "Data tangkapan belum cukup untuk menghitung prediksi kuota."}

    raw_predictions = predictor.predict(series, steps=prediction_months)
    training_metrics = fit_result.get("metrics", {})
    model_train_time = float(training_metrics.get("total_training_time", time.perf_counter() - t0))

    # Stage 2: NSGA-III Multi-Objective Optimization
    nsga3_optimizer = NSGA3QuotaOptimizer(population_size=30, generations=20, seed=42)
    optimized_predictions = nsga3_optimizer.optimize_predictions(raw_predictions, series)
    fitness_scores = nsga3_optimizer.calculate_fitness_scores(
        optimized_predictions, raw_predictions, series
    )
    avg_fitness = round(float(np.mean(fitness_scores)), 4) if fitness_scores else 0.0

    predictions_list: List[Dict[str, Any]] = []
    nsga_optimized_list: List[Dict[str, Any]] = []

    for i in range(prediction_months):
        prediction_date = _add_months(anchor_year, anchor_month, i + 1)
        pred_val = float(raw_predictions[i]) if i < len(raw_predictions) else 0.0
        opt_val = float(optimized_predictions[i]) if i < len(optimized_predictions) else pred_val

        predictions_list.append({
            "date": prediction_date.isoformat(),
            "predicted_value": round(pred_val, 2),
        })
        nsga_optimized_list.append({
            "date": prediction_date.isoformat(),
            "optimized_value": round(opt_val, 2),
        })

    predicted_total = round(sum(p["predicted_value"] for p in predictions_list), 2)
    optimized_total = round(sum(p["optimized_value"] for p in nsga_optimized_list), 2)
    monthly_avg = round(optimized_total / len(nsga_optimized_list), 2) if nsga_optimized_list else 0.0
    delta_pct = round(
        ((optimized_total - predicted_total) / predicted_total * 100.0)
        if predicted_total > 0 else 0.0,
        2,
    )

    meta = MODEL_META[model_key]
    train_time_val = round(model_train_time, 4)

    return {
        "model": model_key,
        "model_label": meta["label"],
        "family": meta["family"],
        "epoch_used": int(training_metrics.get("epochs_used", 0)),
        "confidence": round(float(training_metrics.get("confidence_score", 0.5)), 4),
        "training_time_s": train_time_val,
        "training_time": f"{round(train_time_val, 2)}s",
        "predictions": predictions_list,
        "nsga_optimized": nsga_optimized_list,
        "predicted_total_quota": predicted_total,
        "recommended_quota": optimized_total,
        "recommended_monthly_quota": monthly_avg,
        "nsga_delta_pct": delta_pct,
        "nsga_fitness": avg_fitness,
        "evaluation_metrics": {
            **eval_metrics,
            "training_time_s": train_time_val,
            "nsga_fitness": avg_fitness,
            "nsga_delta_pct": delta_pct,
        },
        "training_metrics": training_metrics,
    }


def predict_and_optimize_quota(
    ship_registration_number: str,
    prediction_months: int = 12,
    epoch_level: int = 5,
    model_type: str = "stl_catboost",
) -> Dict[str, Any]:
    """
    Predict quota with the chosen forecasting model (or compare all 3) and optimize using NSGA-III.
    """
    normalized_model = str(model_type or "stl_catboost").strip().lower()
    if normalized_model not in (*SUPPORTED_MODELS, "compare"):
        return {
            "error": f"Model '{model_type}' tidak didukung. Pilihan valid: stl_catboost, tcn, lstm, compare."
        }

    historical_data, ship, start_month, month_labels = get_historical_catch_series(
        ship_registration_number, months_back=36
    )

    if ship is None:
        return {"error": f"Kapal dengan nomor registrasi {ship_registration_number} tidak ditemukan."}

    today = datetime.now().date()
    if month_labels:
        anchor_year, anchor_month = (int(p) for p in month_labels[-1].split("-"))
    else:
        anchor_year, anchor_month = today.year, today.month

    raw_months_count = len(historical_data)
    if raw_months_count < 3:
        return {
            "error": (
                f"Data riwayat tangkapan kapal {ship.name} ({ship_registration_number}) "
                f"baru {raw_months_count} bulan (minimal 3 bulan untuk prediksi AI). "
                "Tambahkan data tangkapan lagi atau tetapkan kuota awal secara manual."
            )
        }

    is_cold_start = raw_months_count < 7

    if is_cold_start:
        historical_data = synthesize_seasonal_baseline(
            ship, historical_data, last_month=anchor_month
        )
        start_month = ((anchor_month - 24) % 12) + 1

    if normalized_model == "compare":
        comparison_results: List[Dict[str, Any]] = []
        primary_run: Optional[Dict[str, Any]] = None

        for key in SUPPORTED_MODELS:
            run_res = _run_single_pipeline(
                model_key=key,
                series=historical_data,
                prediction_months=prediction_months,
                epoch_level=epoch_level,
                start_month=start_month,
                anchor_year=anchor_year,
                anchor_month=anchor_month,
                skip_holdout=is_cold_start,
            )
            if "error" in run_res:
                return run_res
            comparison_results.append(run_res)

        # Select best model by lowest holdout RMSE (tie-breaker: lowest training_time_s)
        valid_evals = [
            r for r in comparison_results
            if r["evaluation_metrics"].get("evaluation_mode") == "temporal_holdout"
        ]
        if valid_evals:
            primary_run = min(
                valid_evals,
                key=lambda r: (
                    r["evaluation_metrics"].get("rmse", float("inf")),
                    r["training_time_s"],
                ),
            )
            compare_label = f"Komparasi 3 Model (Terbaik: {primary_run['model_label']})"
            best_model_key: Optional[str] = primary_run["model"]
        else:
            primary_run = comparison_results[0]
            compare_label = "Komparasi 3 Model"
            best_model_key = None

        total_compare_time = round(sum(r["training_time_s"] for r in comparison_results), 2)

        return {
            "ship_registration": ship_registration_number,
            "model_type": "compare",
            "model_label": compare_label,
            **({"best_model": best_model_key} if best_model_key else {}),
            "epoch_level": epoch_level,
            "epoch_used": primary_run["epoch_used"],
            "confidence": primary_run["confidence"],
            "is_cold_start": is_cold_start,
            "historical_months_count": raw_months_count,
            "predictions": primary_run["predictions"],
            "lstm_predictions": primary_run["predictions"],
            "nsga_optimized": primary_run["nsga_optimized"],
            "predicted_total_quota": primary_run["predicted_total_quota"],
            "recommended_quota": primary_run["recommended_quota"],
            "recommended_monthly_quota": primary_run["recommended_monthly_quota"],
            "training_time": f"{total_compare_time}s",
            "evaluation_metrics": primary_run["evaluation_metrics"],
            "training_metrics": primary_run["training_metrics"],
            "comparison_results": [
                {
                    "model": r["model"],
                    "model_label": r["model_label"],
                    "family": r["family"],
                    "epoch_used": r["epoch_used"],
                    "confidence": r["confidence"],
                    "training_time": r["training_time"],
                    "training_time_s": r["training_time_s"],
                    "rmse": r["evaluation_metrics"]["rmse"],
                    "mae": r["evaluation_metrics"]["mae"],
                    "mape_pct": r["evaluation_metrics"]["mape_pct"],
                    "eval_horizon": r["evaluation_metrics"]["eval_horizon"],
                    "evaluation_mode": r["evaluation_metrics"]["evaluation_mode"],
                    "predicted_total_quota": r["predicted_total_quota"],
                    "recommended_quota": r["recommended_quota"],
                    "recommended_monthly_quota": r["recommended_monthly_quota"],
                    "nsga_delta_pct": r["nsga_delta_pct"],
                    "nsga_fitness": r["nsga_fitness"],
                    "predictions": r["predictions"],
                    "nsga_optimized": r["nsga_optimized"],
                }
                for r in comparison_results
            ],
        }

    single_res = _run_single_pipeline(
        model_key=normalized_model,
        series=historical_data,
        prediction_months=prediction_months,
        epoch_level=epoch_level,
        start_month=start_month,
        anchor_year=anchor_year,
        anchor_month=anchor_month,
        skip_holdout=is_cold_start,
    )
    if "error" in single_res:
        return single_res

    return {
        "ship_registration": ship_registration_number,
        "model_type": single_res["model"],
        "model_label": single_res["model_label"],
        "best_model": single_res["model"],
        "epoch_level": epoch_level,
        "epoch_used": single_res["epoch_used"],
        "confidence": single_res["confidence"],
        "is_cold_start": is_cold_start,
        "historical_months_count": raw_months_count,
        "predictions": single_res["predictions"],
        "lstm_predictions": single_res["predictions"],
        "nsga_optimized": single_res["nsga_optimized"],
        "predicted_total_quota": single_res["predicted_total_quota"],
        "recommended_quota": single_res["recommended_quota"],
        "recommended_monthly_quota": single_res["recommended_monthly_quota"],
        "training_time": single_res["training_time"],
        "evaluation_metrics": single_res["evaluation_metrics"],
        "training_metrics": single_res["training_metrics"],
        "comparison_results": [],
    }


def generate_quota_recommendation(optimized_results=None):
    """
    Generate a final quota recommendation based on optimized predictions.
    """
    if optimized_results:
        optimized_avg = sum(r["optimized_quota"] for r in optimized_results) / len(optimized_results)
        return {"quota": round(optimized_avg)}

    return {
        "recommendation": (
            "Data historis belum cukup untuk menghitung prediksi yang akurat. "
            "Tambahkan lebih banyak laporan tangkapan terlebih dahulu."
        )
    }
