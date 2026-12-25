# Quota Prediction API Documentation

## Overview

The Quota Prediction API provides intelligent fishing quota recommendations for ships based on their historical catch reports. It uses a selectable two-stage pipeline pairing a forecasting model with NSGA-III multi-objective optimization:

1. **Stage 1 — Forecasting Models (`model_type`)**:
   - `stl_catboost` *(default)*: **STL Decomposition + CatBoost** (Machine Learning)
   - `tcn`: **Temporal Convolutional Network** (Deep Learning)
   - `lstm`: **LSTM** (existing baseline neural predictor)
   - `compare`: runs all three models together and reports temporal holdout evaluation metrics (`rmse`, `mae`, `mape_pct`, `training_time_s`) plus `best_model`
2. **Stage 2 — NSGA-III (Non-dominated Sorting Genetic Algorithm III)**: Optimizes predicted monthly quotas based on catch productivity, sustainability, quota fidelity, and social equity.

## Sequential Process

1. **Forecasting Stage**: Selected model (`stl_catboost`, `tcn`, or `lstm`, or all three in `compare` mode) normalizes historical catches (`ton -> kg`), fills continuous calendar months, requires at least `3` real catch months (`0–2` months returns `400 Bad Request`), extends `3–6` real months via cold-start seasonal baseline without synthetic holdout (`cold_start_no_holdout`), computes real `temporal_holdout` metrics at `14+` real months, and forecasts `6–12` months ahead.
2. **Optimization Stage (NSGA-III)**: Evaluates multi-objective Pareto solutions around the forecast and returns monthly optimized quotas (`nsga_optimized`), `recommended_quota`, and `recommended_monthly_quota`.

## Endpoint

**POST** `/api/ships/predict-quota/`

> Rate-limited by `PredictQuotaThrottle` (`scope = 'predict_quota'`, `20/minute`).

## Authentication & Access Scope

This endpoint requires authentication. Include your token in the Authorization header:

```
Authorization: Token <your_token>
```

- **Privileged roles (`superadmin`, `admin`, `regulator`, staff/superuser)**: May predict quotas for any registered vessel.
- **`owner` & `captain` roles**: Scoped strictly to vessels owned by the logged-in owner (`ship.owner_id == user.owner.id`) or commanded by the logged-in captain (`ship.captain_id == user.captain.id`); cross-vessel requests return `403 Forbidden`.

## Request Body

```json
{
  "ship_registration_number": "REG-1234",
  "prediction_months": 12,
  "epoch_level": 5,
  "model_type": "stl_catboost"
}
```

### Parameters

| Parameter | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `ship_registration_number` | string | Yes | Registration number of the ship to predict quotas for |
| `prediction_months` | integer | No | Forecast horizon in months (`6`–`12`, default `12`) |
| `epoch_level` | integer | No | Training effort/iteration level (`1`–`5`, default `5`) |
| `model_type` | string | No | Forecasting model: `'stl_catboost'` (default), `'tcn'`, `'lstm'`, or `'compare'` |

## Response

Returns `QuotaPredictionResponseSerializer` fields:

```json
{
  "ship_registration_number": "string",
  "ship_name": "string",
  "model_type": "stl_catboost | tcn | lstm | compare",
  "model_label": "string",
  "best_model": "string (present in compare mode)",
  "epoch_level": "integer (1-5)",
  "epoch_used": "integer",
  "confidence": "float",
  "is_cold_start": "boolean",
  "historical_months_count": "integer",
  "predictions": [{ "date": "YYYY-MM-DD", "predicted_value": "float" }],
  "lstm_predictions": [{ "date": "YYYY-MM-DD", "predicted_value": "float" }],
  "nsga_optimized": [{ "date": "YYYY-MM-DD", "optimized_value": "float" }],
  "predicted_total_quota": "float",
  "recommended_quota": "float",
  "recommended_monthly_quota": "float",
  "training_time": "string",
  "evaluation_metrics": {
    "rmse": "float",
    "mae": "float",
    "mape_pct": "float",
    "eval_horizon": "integer",
    "evaluation_mode": "string",
    "training_time_s": "float",
    "nsga_fitness": "float",
    "nsga_delta_pct": "float"
  },
  "comparison_results": [
    {
      "model": "stl_catboost | tcn | lstm",
      "model_label": "string",
      "family": "string",
      "epoch_used": "integer",
      "confidence": "float",
      "training_time": "string",
      "training_time_s": "float",
      "rmse": "float",
      "mae": "float",
      "mape_pct": "float",
      "eval_horizon": "integer",
      "evaluation_mode": "string",
      "predicted_total_quota": "float",
      "recommended_quota": "float",
      "recommended_monthly_quota": "float",
      "nsga_delta_pct": "float",
      "nsga_fitness": "float",
      "predictions": [{ "date": "YYYY-MM-DD", "predicted_value": "float" }],
      "nsga_optimized": [{ "date": "YYYY-MM-DD", "optimized_value": "float" }]
    }
  ]
}
```

> `lstm_predictions` mirrors `predictions` for backward compatibility.

## Example Request

```bash
curl -X POST \
  http://localhost:8000/api/ships/predict-quota/ \
  -H 'Authorization: Token your_auth_token' \
  -H 'Content-Type: application/json' \
  -d '{
    "ship_registration_number": "REG-1234",
    "prediction_months": 12,
    "epoch_level": 5,
    "model_type": "compare"
  }'
```

## Example Response

```json
{
  "ship_registration_number": "REG-1234",
  "ship_name": "KM Samudera Jaya",
  "model_type": "stl_catboost",
  "model_label": "STL + CatBoost",
  "epoch_level": 5,
  "epoch_used": 300,
  "confidence": 0.92,
  "is_cold_start": false,
  "historical_months_count": 24,
  "predictions": [
    { "date": "2027-01-01", "predicted_value": 1359.0 }
  ],
  "lstm_predictions": [
    { "date": "2027-01-01", "predicted_value": 1359.0 }
  ],
  "nsga_optimized": [
    { "date": "2027-01-01", "optimized_value": 2436.0 }
  ],
  "predicted_total_quota": 20349.0,
  "recommended_quota": 23711.0,
  "recommended_monthly_quota": 1975.9,
  "training_time": "0.08s",
  "evaluation_metrics": {
    "rmse": 55.03,
    "mae": 52.55,
    "mape_pct": 2.87,
    "eval_horizon": 4,
    "evaluation_mode": "temporal_holdout",
    "training_time_s": 0.08,
    "nsga_fitness": 0.724,
    "nsga_delta_pct": 16.52
  }
}
```

## Error Responses

### 400 Bad Request

```json
{
  "error": "Data riwayat tangkapan kapal KM Maritim (REG-9999) baru 2 bulan (minimal 3 bulan untuk prediksi AI). Tambahkan data tangkapan lagi atau tetapkan kuota awal secara manual."
}
```

Or validation error on malformed payload:

```json
{
  "error": "Invalid input data",
  "details": {
    "ship_registration_number": ["This field is required."]
  }
}
```

### 404 Not Found

```json
{
  "error": "Kapal dengan nomor registrasi KM-2023-001 tidak ditemukan"
}
```

## Algorithm Details

### Forecasting Models (Stage 1)

- **STL + CatBoost (`stl_catboost`)**: Decomposes catch series into trend, seasonal, and residual components via `statsmodels` STL, then trains gradient-boosted trees with `catboost`.
- **TCN (`tcn`)**: Dilated causal 1D convolutional neural network (`torch`) capturing multi-scale temporal lags.
- **LSTM Baseline (`lstm`)**: Existing sequential neural baseline preserved for research comparison (`compare` runs all three on identical temporal holdout splits).

### NSGA-III (Stage 2 Optimization)

Multi-objective evolutionary optimizer (`platypus-opt`) balancing catch productivity, sustainability, quota fidelity, and social equity around the selected Stage 1 forecast.

## Requirements

- `numpy`
- `pandas`
- `scikit-learn`
- `statsmodels`
- `catboost`
- `torch`
- `platypus-opt`

These are included in `requirements.txt`.

## Implementation Details

The implementation follows these principles:

1. **Sequential Design**: LSTM predictions are optimized by NSGA-III in a single process
2. **Modular Architecture**: Separate modules for serializers, ML models, and views
3. **Django Integration**: Uses Django REST Framework for API endpoints
4. **Type Safety**: Proper type annotations and error handling
5. **Documentation**: OpenAPI/Swagger documentation with drf-spectacular
6. **Scalability**: Efficient database queries and caching strategies

## Usage Recommendations

1. **Data Quality**: Ensure comprehensive historical catch data for accurate predictions
2. **Regular Updates**: Update predictions periodically as new catch data becomes available
3. **Parameter Tuning**: Adjust prediction_months based on planning horizons
4. **Validation**: Validate predictions against actual catches to improve model accuracy

## Limitations

1. **Data Dependency**: Accuracy depends on quality and quantity of historical data
2. **Simplified Models**: Current implementation uses simplified versions of complex algorithms
3. **Environmental Factors**: Does not account for external factors like weather, regulations, or market conditions
4. **Seasonal Variations**: Basic seasonal pattern recognition without advanced time-series analysis

For production use, consider implementing more sophisticated versions of these algorithms with proper ML libraries.
