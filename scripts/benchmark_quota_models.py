"""
Benchmark & Evaluasi Komparasi 3 Model Prediksi Kuota Kapal + Optimasi NSGA-III
Tugas Akhir FishPro

Model yang dibandingkan:
1. Baseline Existing : LSTM (NumPy, existing di ships/infrastructure/ml/lstm_predictor.py)
2. Rumpun ML         : STL Decomposition + CatBoost (stl_catboost_predictor.py)
3. Rumpun DL         : TCN / Temporal Convolutional Network (tcn_predictor.py)

Tahap optimasi tetap menggunakan NSGA-III (nsga3_optimizer.py).
Dataset: data/samples/catch_data_36_months.csv (maks. 33 bulan per kapal + simulasi cold-start < 7 bulan).
"""

import json
import math
import os
import random
import sys
import time
from types import SimpleNamespace
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

# Ensure fco-b root is on PYTHONPATH
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from ships.infrastructure.ml.lstm_predictor import LSTMQuotaPredictor
from ships.infrastructure.ml.stl_catboost_predictor import STLCatBoostQuotaPredictor
from ships.infrastructure.ml.tcn_predictor import TCNQuotaPredictor
from ships.infrastructure.ml.nsga3_optimizer import NSGA3QuotaOptimizer
from ships.infrastructure.ml.data_generator import synthesize_seasonal_baseline


def compute_metrics(y_true: List[float], y_pred: List[float]) -> Dict[str, float]:
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    err = yp - yt
    rmse = float(np.sqrt(np.mean(err ** 2)))
    mae = float(np.mean(np.abs(err)))
    denom = np.where(np.abs(yt) > 1e-8, np.abs(yt), 1.0)
    mape = float(np.mean(np.abs(err) / denom) * 100.0)
    return {
        "rmse": round(rmse, 4),
        "mae": round(mae, 4),
        "mape_pct": round(mape, 4),
    }


def load_monthly_series(csv_path: str) -> Dict[str, Dict[str, Any]]:
    df = pd.read_csv(csv_path)
    df["month"] = pd.to_datetime(df["catch_date"]).dt.to_period("M")

    # Known GT defaults for sample ships when CSV omits gross_tonnage
    gt_defaults = {
        "REG-2026-0412": 45.0,
        "REG-2026-0550": 60.0,
    }

    ships: Dict[str, Dict[str, Any]] = {}
    for reg, grp in df.groupby("ship_registration"):
        monthly = grp.groupby("month")["quantity"].sum().sort_index()
        ships[str(reg)] = {
            "registration_number": str(reg),
            "ship_name": str(grp["ship_name"].iloc[0]),
            "annual_quota": float(grp["quota_amount"].iloc[0]),
            "gross_tonnage": gt_defaults.get(str(reg), 50.0),
            "months": [str(m) for m in monthly.index],
            "month_numbers": [int(m.month) for m in monthly.index],
            "values": [float(v) for v in monthly.values],
        }
    return ships


def run_single_model(
    model_key: str,
    train_data: List[float],
    horizon: int,
    start_month: int,
    epoch_level: int = 5,
    seed: int = 42,
) -> Dict[str, Any]:
    random.seed(seed)
    np.random.seed(seed)

    t0 = time.perf_counter()
    if model_key == "lstm":
        predictor = LSTMQuotaPredictor(lookback_months=6, hidden_size=32)
        fit_res = predictor.fit(train_data, epoch_level=epoch_level)
    elif model_key == "stl_catboost":
        predictor = STLCatBoostQuotaPredictor(lookback_months=6, random_seed=seed)
        fit_res = predictor.fit(train_data, epoch_level=epoch_level, start_month=start_month)
    elif model_key == "tcn":
        predictor = TCNQuotaPredictor(lookback_months=6, random_seed=seed)
        fit_res = predictor.fit(train_data, epoch_level=epoch_level, start_month=start_month)
    else:
        raise ValueError(f"Unknown model key: {model_key}")

    preds = predictor.predict(train_data, steps=horizon)
    elapsed_predict = time.perf_counter() - t0

    metrics = fit_res.get("metrics", {})
    train_time = float(metrics.get("total_training_time", elapsed_predict))

    # Deterministic NSGA-III optimization
    random.seed(seed)
    np.random.seed(seed)
    t_opt0 = time.perf_counter()
    optimizer = NSGA3QuotaOptimizer(population_size=30, generations=20)
    optimized = optimizer.optimize_lstm_predictions(preds, train_data)
    opt_time = time.perf_counter() - t_opt0

    fitness_scores = optimizer.calculate_fitness_scores(optimized, preds, train_data)
    avg_fitness = float(np.mean(fitness_scores)) if fitness_scores else 0.0

    raw_sum = float(sum(preds))
    opt_sum = float(sum(optimized))
    delta_pct = ((opt_sum - raw_sum) / raw_sum * 100.0) if raw_sum > 0 else 0.0

    return {
        "model": model_key,
        "predictions": [round(float(x), 2) for x in preds],
        "nsga_optimized": [round(float(x), 2) for x in optimized],
        "training_time_s": round(train_time, 4),
        "total_pipeline_time_s": round(elapsed_predict + opt_time, 4),
        "epochs_used": metrics.get("epochs_used", 0),
        "confidence": metrics.get("confidence_score", 0.0),
        "forecast_total_kg": round(raw_sum, 2),
        "nsga_total_kg": round(opt_sum, 2),
        "nsga_monthly_avg_kg": round(opt_sum / max(len(optimized), 1), 2),
        "nsga_delta_pct": round(delta_pct, 2),
        "nsga_fitness": round(avg_fitness, 4),
    }


def evaluate_ship_splits(ship_info: Dict[str, Any]) -> List[Dict[str, Any]]:
    values = ship_info["values"]
    month_nums = ship_info["month_numbers"]
    reg = ship_info["registration_number"]
    name = ship_info["ship_name"]
    ship_obj = SimpleNamespace(gross_tonnage=ship_info["gross_tonnage"])

    scenarios: List[Tuple[str, List[float], List[float], int]] = [
        ("holdout_6m", values[:-6], values[-6:], month_nums[0]),
        ("holdout_9m", values[:-9], values[-9:], month_nums[0]),
        ("holdout_12m", values[:-12], values[-12:], month_nums[0]),
    ]

    # Cold-start scenarios (< 7 months observed, synthesized to 24 months)
    for k in (3, 5):
        observed = values[:k]
        synth_train = synthesize_seasonal_baseline(ship_obj, observed)
        # Note: synthesize_seasonal_baseline places `observed` at the tail [-k:],
        # so the next unseen months start after month_nums[k-1].
        # To evaluate against actual observed months k..k+6, shift start_month accordingly:
        # tail month is month_nums[k-1], so index 0 of 24-month synthesized series is
        # (month_nums[k-1] - 23 - 1) mod 12 + 1
        tail_month = month_nums[k - 1]
        synth_start_month = ((tail_month - 24) % 12) + 1
        actual_next_6 = values[k:k + 6]
        scenarios.append((f"cold_start_{k}m_to_6m", synth_train, actual_next_6, synth_start_month))

    records: List[Dict[str, Any]] = []
    for scenario_name, train_seq, test_seq, start_m in scenarios:
        horizon = len(test_seq)
        for model_key in ("lstm", "stl_catboost", "tcn"):
            res = run_single_model(
                model_key=model_key,
                train_data=train_seq,
                horizon=horizon,
                start_month=start_m,
                epoch_level=5,
                seed=42,
            )
            acc = compute_metrics(test_seq, res["predictions"])
            nsga_acc = compute_metrics(test_seq, res["nsga_optimized"])
            records.append({
                "ship": reg,
                "ship_name": name,
                "scenario": scenario_name,
                "train_months": len(train_seq),
                "horizon_months": horizon,
                "model": model_key,
                **acc,
                "nsga_rmse": nsga_acc["rmse"],
                "nsga_mae": nsga_acc["mae"],
                "nsga_mape_pct": nsga_acc["mape_pct"],
                "training_time_s": res["training_time_s"],
                "total_time_s": res["total_pipeline_time_s"],
                "epochs_used": res["epochs_used"],
                "confidence": res["confidence"],
                "actual_total_kg": round(sum(test_seq), 2),
                "forecast_total_kg": res["forecast_total_kg"],
                "nsga_total_kg": res["nsga_total_kg"],
                "nsga_delta_pct": res["nsga_delta_pct"],
                "nsga_fitness": res["nsga_fitness"],
            })
    return records


def main():
    csv_path = os.path.join(BASE_DIR, "data", "samples", "catch_data_36_months.csv")
    ships = load_monthly_series(csv_path)

    all_records: List[Dict[str, Any]] = []
    for reg, info in ships.items():
        all_records.extend(evaluate_ship_splits(info))

    df_res = pd.DataFrame(all_records)
    print("\n=== HASIL KOMPARASI PER KAPAL & SKENARIO ===")
    cols = [
        "ship", "scenario", "model", "rmse", "mae", "mape_pct",
        "training_time_s", "forecast_total_kg", "nsga_total_kg",
        "actual_total_kg", "nsga_delta_pct", "nsga_fitness",
    ]
    print(df_res[cols].to_string(index=False))

    print("\n=== RATA-RATA PER SKENARIO & MODEL ===")
    summary = (
        df_res.groupby(["scenario", "model"], sort=False)[
            ["rmse", "mae", "mape_pct", "training_time_s", "nsga_delta_pct", "nsga_fitness"]
        ]
        .mean()
        .round(4)
    )
    print(summary.to_string())

    out_json = os.path.join(BASE_DIR, "data", "samples", "benchmark_results.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(all_records, f, indent=2)
    print(f"\nSaved detailed results to {out_json}")


if __name__ == "__main__":
    main()
