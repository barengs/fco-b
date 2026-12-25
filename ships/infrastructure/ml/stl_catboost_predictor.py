"""
STL Decomposition + CatBoost Quota Predictor
Hybrid Machine Learning model combining Seasonal-Trend decomposition using Loess (STL)
with CatBoost gradient boosted decision trees for vessel catch forecasting.
"""

import math
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from catboost import CatBoostRegressor
from statsmodels.tsa.seasonal import STL


class STLCatBoostQuotaPredictor:
    """
    Hybrid STL + CatBoost time-series predictor.

    Workflow:
    1. Decompose the training series into Trend (T), Seasonal (S), and Residual (R) via STL.
    2. Extract cyclic seasonal component per calendar/cycle phase.
    3. Train CatBoostRegressor on supervised lag & STL features over the deseasonalized
       series (T + R) or trend-anchored target with autoregressive forecasting.
    4. Recombine forecasted deseasonalized output with projected seasonal phase.
    """

    def __init__(
        self,
        lookback_months: int = 6,
        period: int = 12,
        seasonal_window: int = 7,
        random_seed: int = 42,
    ):
        self.lookback_months = lookback_months
        self.period = period
        self.seasonal_window = seasonal_window if seasonal_window % 2 == 1 else seasonal_window + 1
        self.random_seed = random_seed

        self.model: Optional[CatBoostRegressor] = None
        self.seasonal_pattern: np.ndarray = np.zeros(period, dtype=float)
        self.deseasonalized_history: np.ndarray = np.array([], dtype=float)
        self.trend_history: np.ndarray = np.array([], dtype=float)
        self.trend_slope: float = 0.0
        self.start_month_index: int = 0
        self.training_metrics: Dict[str, Any] = {}
        self._fallback_mean: float = 0.0
        self._fallback_last: float = 0.0
        self._constant_deseasonalized: Optional[float] = None

    @staticmethod
    def level_to_iterations(level: int) -> int:
        """Map user precision level (1-5) to CatBoost boosting iterations."""
        mapping = {
            1: 80,
            2: 150,
            3: 250,
            4: 400,
            5: 600,
        }
        return mapping.get(level, 600)

    def _decompose(self, series: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Decompose 1D series into (trend, seasonal, resid).
        Uses STL(period=12) when enough observations exist, with safe short-series fallback.
        """
        n = len(series)
        if n >= 14:
            stl = STL(
                series,
                period=self.period,
                seasonal=max(7, self.seasonal_window),
                robust=True,
            ).fit()
            return (
                np.asarray(stl.trend, dtype=float),
                np.asarray(stl.seasonal, dtype=float),
                np.asarray(stl.resid, dtype=float),
            )

        # Fallback for short series (7 <= n < 14): linear trend + damped seasonal deviations
        x = np.arange(n, dtype=float)
        if n >= 2 and np.var(series) > 1e-10:
            slope, intercept = np.polyfit(x, series, 1)
            trend = slope * x + intercept
        else:
            trend = np.full(n, float(np.mean(series)), dtype=float)

        detrended = series - trend
        seasonal = np.zeros(n, dtype=float)
        if n >= self.period:
            phase_means = np.zeros(self.period, dtype=float)
            for p in range(self.period):
                vals = detrended[p::self.period]
                if len(vals) > 0:
                    phase_means[p] = float(np.mean(vals))
            phase_means -= float(np.mean(phase_means))
            for i in range(n):
                seasonal[i] = phase_means[i % self.period]

        resid = series - trend - seasonal
        return trend, seasonal, resid

    def _extract_seasonal_cycle(self, seasonal: np.ndarray) -> np.ndarray:
        """Build a stable 12-month seasonal lookup cycle from the decomposed seasonal series."""
        n = len(seasonal)
        cycle = np.zeros(self.period, dtype=float)
        if n >= self.period * 2:
            # Blend last two cycles (60% recent cycle, 40% prior cycle) for noise robustness
            for offset in range(self.period):
                idx_last = n - self.period + offset
                idx_prev = n - 2 * self.period + offset
                phase = idx_last % self.period
                cycle[phase] = 0.6 * seasonal[idx_last] + 0.4 * seasonal[idx_prev]
        elif n >= self.period:
            for offset in range(self.period):
                idx = n - self.period + offset
                cycle[idx % self.period] = seasonal[idx]
        else:
            for idx in range(n):
                cycle[idx % self.period] = seasonal[idx]

        cycle -= float(np.mean(cycle))
        return cycle

    @staticmethod
    def _build_feature_row(
        deseasonalized_window: Sequence[float],
        step_index: int,
        period: int,
        trend_anchor: float,
        seasonal_value: float,
        start_month_index: int = 0,
    ) -> List[float]:
        """Construct engineered tabular features for CatBoost at a single time step."""
        win = np.asarray(deseasonalized_window, dtype=float)
        # Reverse lags: lag_1 is most recent observation
        lags = list(win[::-1])
        rolling_mean_3 = float(np.mean(win[-3:]))
        rolling_mean_all = float(np.mean(win))
        rolling_std_3 = float(np.std(win[-3:])) if len(win) >= 3 else 0.0
        momentum_1 = float(win[-1] - win[-2]) if len(win) >= 2 else 0.0
        momentum_3 = float(win[-1] - win[-3]) if len(win) >= 3 else momentum_1

        phase = (start_month_index + step_index) % period
        angle = 2.0 * math.pi * (phase / float(period))
        month_sin = math.sin(angle)
        month_cos = math.cos(angle)

        return lags + [
            rolling_mean_3,
            rolling_mean_all,
            rolling_std_3,
            momentum_1,
            momentum_3,
            trend_anchor,
            seasonal_value,
            month_sin,
            month_cos,
        ]

    def fit(
        self,
        historical_data: Sequence[float],
        epoch_level: int = 5,
        early_stopping: bool = True,
        validation_split: float = 0.2,
        start_month: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Fit STL decomposition + CatBoostRegressor on historical catch series."""
        series = np.asarray(list(historical_data), dtype=float)
        self._fallback_mean = float(np.mean(series)) if len(series) > 0 else 0.0
        self._fallback_last = float(series[-1]) if len(series) > 0 else 0.0

        if len(series) < 5:
            return {"method": "average", "value": self._fallback_mean}

        eff_lookback = min(self.lookback_months, max(2, len(series) - 3))

        # 0-based phase offset (e.g. Jan -> 0 .. Dec -> 11)
        self.start_month_index = ((start_month - 1) % self.period) if start_month else 0

        start_time = time.time()

        # 1. STL Decomposition strictly on historical training series (zero future leakage)
        trend, seasonal, resid = self._decompose(series)
        deseasonalized = trend + resid

        self.trend_history = trend
        self.deseasonalized_history = deseasonalized
        self.seasonal_pattern = self._extract_seasonal_cycle(seasonal)

        # Estimate local damped trend slope from tail of STL trend
        if len(trend) >= 4:
            self.trend_slope = float(np.mean(np.diff(trend[-4:])))
        elif len(trend) >= 2:
            self.trend_slope = float(trend[-1] - trend[-2])
        else:
            self.trend_slope = 0.0

        # 2. Construct supervised dataset over deseasonalized component (T + R)
        X_rows: List[List[float]] = []
        y_vals: List[float] = []
        for t in range(eff_lookback, len(deseasonalized)):
            window = deseasonalized[t - eff_lookback:t]
            feat = self._build_feature_row(
                deseasonalized_window=window,
                step_index=t,
                period=self.period,
                trend_anchor=float(trend[t - 1]),
                seasonal_value=float(seasonal[t]),
                start_month_index=self.start_month_index,
            )
            X_rows.append(feat)
            y_vals.append(float(deseasonalized[t]))

        X = np.asarray(X_rows, dtype=float)
        y = np.asarray(y_vals, dtype=float)
        self._active_lookback = eff_lookback

        if len(X) < 3:
            return {"method": "insufficient_data", "value": self._fallback_last}

        # Chronological train/val split
        split_idx = max(2, int(len(X) * (1.0 - validation_split)))
        if split_idx >= len(X):
            split_idx = len(X) - 1

        self._constant_deseasonalized = None
        X_train, X_val = X[:split_idx], X[split_idx:]
        y_train, y_val = y[:split_idx], y[split_idx:]

        if float(np.ptp(y_train)) < 1e-8:
            # Pure constant deseasonalized component (zero trend/noise): bypass CatBoost constant-target error
            self._constant_deseasonalized = float(y_train[0])
            self.model = None
            total_training_time = time.time() - start_time
            val_rmse = float(np.sqrt(np.mean((y_val - self._constant_deseasonalized) ** 2))) if len(y_val) > 0 else 0.0
            mean_scale = float(np.mean(np.abs(series))) + 1e-8
            confidence_score = max(0.1, min(0.99, 1.0 - (val_rmse / mean_scale)))
            self.training_metrics = {
                "model_type": "stl_catboost",
                "epoch_level": epoch_level,
                "epochs_used": 1,
                "max_epochs": self.level_to_iterations(epoch_level),
                "train_losses": [0.0],
                "val_losses": [round(val_rmse, 4)],
                "final_train_mse": 0.0,
                "final_val_mse": round(val_rmse ** 2, 4),
                "total_training_time": total_training_time,
                "confidence_score": round(confidence_score, 4),
                "early_stopped": False,
            }
            return {
                "method": "stl_catboost",
                "trained": True,
                "metrics": self.training_metrics,
            }

        iterations = self.level_to_iterations(epoch_level)
        self.model = CatBoostRegressor(
            iterations=iterations,
            depth=4,
            learning_rate=0.05,
            l2_leaf_reg=3.0,
            loss_function="RMSE",
            eval_metric="RMSE",
            random_seed=self.random_seed,
            verbose=False,
            allow_writing_files=False,
        )

        use_eval = early_stopping and len(X_val) >= 2
        if use_eval:
            self.model.fit(
                X_train,
                y_train,
                eval_set=(X_val, y_val),
                early_stopping_rounds=25,
                use_best_model=True,
                verbose=False,
            )
        else:
            self.model.fit(X, y, verbose=False)

        total_training_time = time.time() - start_time

        # Compute training and validation error metrics for diagnostics & confidence
        train_pred = self.model.predict(X_train)
        train_mse = float(np.mean((train_pred - y_train) ** 2))
        if len(X_val) > 0:
            val_pred = self.model.predict(X_val)
            val_rmse = float(np.sqrt(np.mean((val_pred - y_val) ** 2)))
            val_mse = float(val_rmse ** 2)
        else:
            val_rmse = float(np.sqrt(train_mse))
            val_mse = train_mse

        mean_scale = float(np.mean(np.abs(series))) + 1e-8
        confidence_score = max(0.1, min(0.99, 1.0 - (val_rmse / mean_scale)))

        evals_result = self.model.get_evals_result() if hasattr(self.model, "get_evals_result") else {}
        learn_curve = evals_result.get("learn", {}).get("RMSE", [float(np.sqrt(train_mse))])
        val_curve = evals_result.get("validation", {}).get("RMSE", [val_rmse])

        best_iter = self.model.get_best_iteration()
        epochs_used = (
            int(best_iter) + 1
            if best_iter is not None and best_iter >= 0
            else int(self.model.tree_count_)
        )

        self.training_metrics = {
            "model_type": "stl_catboost",
            "epoch_level": epoch_level,
            "epochs_used": epochs_used,
            "max_epochs": iterations,
            "train_losses": [round(float(v), 4) for v in learn_curve[-20:]],
            "val_losses": [round(float(v), 4) for v in val_curve[-20:]],
            "final_train_mse": round(train_mse, 4),
            "final_val_mse": round(val_mse, 4),
            "total_training_time": total_training_time,
            "confidence_score": round(confidence_score, 4),
            "early_stopped": bool(use_eval and epochs_used < iterations),
        }

        return {
            "method": "stl_catboost",
            "trained": True,
            "metrics": self.training_metrics,
        }

    def predict(self, historical_data: Sequence[float], steps: int = 12) -> List[float]:
        """Autoregressively forecast future monthly catches by combining CatBoost + STL seasonal cycle."""
        series = np.asarray(list(historical_data), dtype=float)
        if self._constant_deseasonalized is not None:
            base_len = len(series)
            return [
                max(
                    0.0,
                    self._constant_deseasonalized
                    + float(self.seasonal_pattern[(self.start_month_index + base_len + step) % self.period]),
                )
                for step in range(steps)
            ]
        eff_lookback = getattr(self, "_active_lookback", self.lookback_months)
        if self.model is None or len(series) < eff_lookback:
            base = float(series[-1]) if len(series) > 0 else self._fallback_mean
            return [max(0.0, base)] * steps

        # Use deseasonalized tail from fit when series matches, or decompose provided history
        if len(series) == len(self.deseasonalized_history):
            deseason_buf = list(self.deseasonalized_history[-eff_lookback:])
            last_trend = float(self.trend_history[-1])
            base_len = len(series)
        else:
            trend, seasonal, resid = self._decompose(series)
            deseason = trend + resid
            deseason_buf = list(deseason[-eff_lookback:])
            last_trend = float(trend[-1])
            base_len = len(series)

        predictions: List[float] = []
        damping = 0.85

        for step in range(steps):
            step_idx = base_len + step
            phase = (self.start_month_index + step_idx) % self.period
            seasonal_val = float(self.seasonal_pattern[phase])
            projected_trend = last_trend + self.trend_slope * (damping ** (step + 1))

            feat = self._build_feature_row(
                deseasonalized_window=deseason_buf[-eff_lookback:],
                step_index=step_idx,
                period=self.period,
                trend_anchor=projected_trend,
                seasonal_value=seasonal_val,
                start_month_index=self.start_month_index,
            )

            pred_deseason = float(self.model.predict(np.asarray([feat], dtype=float))[0])
            # Blend gentle damped trend continuity so tree predictions follow long-horizon drift smoothly
            pred_deseason_adj = 0.85 * pred_deseason + 0.15 * projected_trend
            deseason_buf.append(pred_deseason_adj)
            last_trend = projected_trend

            combined = max(0.0, pred_deseason_adj + seasonal_val)
            predictions.append(combined)

        return predictions
