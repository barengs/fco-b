"""
WPP Potential Machine Learning Predictor (Infrastructure Layer)

Uses scikit-learn RandomForestRegressor models trained dynamically on historical
per-(WPP, month) fleet activity & CPUE (Catch Per Unit Effort) series to rank
Indonesia's 11 WPP NRI fishing zones.

Gracefully falls back to deterministic empirical popularity + CPUE aggregation
when historical monthly lag transitions are below MIN_TRAINING_SAMPLES.
"""

from collections import defaultdict
from datetime import date
import logging
import math
from typing import Any, Dict, List, Optional, Tuple

from django.utils import timezone

try:
    import numpy as np
    from sklearn.ensemble import RandomForestRegressor

    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False

from regions.models import FishingArea
from ships.models import Quota
from ..models import CatchDetail

logger = logging.getLogger(__name__)


INDO_MONTHS: Dict[int, str] = {
    1: "Januari",
    2: "Februari",
    3: "Maret",
    4: "April",
    5: "Mei",
    6: "Juni",
    7: "Juli",
    8: "Agustus",
    9: "September",
    10: "Oktober",
    11: "November",
    12: "Desember",
}

FEATURE_NAMES: List[str] = [
    "wpp_id",
    "month_sin",
    "month_cos",
    "ships_lag_1",
    "trips_lag_1",
    "cpue_lag_1",
    "trips_momentum",
    "rolling_cpue_3m",
    "avg_gt_lag_1",
]


def normalize_quantity_kg(quantity: Any, unit: Optional[str]) -> float:
    """Normalize weight quantity to kilograms."""
    qty = float(quantity or 0.0)
    unit_str = str(unit or "kg").strip().lower()
    if unit_str in ("ton", "tons", "tonnes", "t"):
        return qty * 1000.0
    return qty


def clean_wpp_code(code: Optional[str]) -> str:
    """Extract canonical numeric WPP code such as '571' or '712'."""
    return (
        str(code or "")
        .upper()
        .replace("WPPNRI", "")
        .replace("WPP", "")
        .replace("NRI", "")
        .replace("-", "")
        .strip()
    )


class WppPotentialPredictor:
    """
    Dual-target RandomForestRegressor predictor for WPP fishing potential:
    1. Predicts next-month vessel activity (`trips` / fleet popularity) per WPP.
    2. Predicts next-month yield efficiency (`cpue_kg_per_trip`) per WPP.
    Combines normalized predictions (50% popularity + 50% CPUE) into a 0-100 index.
    """

    MIN_TRAINING_SAMPLES = 6

    def __init__(
        self,
        n_estimators: int = 100,
        max_depth: int = 8,
        min_samples_leaf: int = 2,
        random_state: int = 42,
    ):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.min_samples_leaf = min_samples_leaf
        self.random_state = random_state

    def _collect_database_metrics(self) -> Tuple[List[FishingArea], Dict[int, Dict[str, Any]]]:
        """Query CatchDetail, Ship, Quota, and FishingArea once and group by WPP & month."""
        areas = list(FishingArea.objects.all().order_by("code"))
        if not areas:
            return [], {}

        area_stats: Dict[int, Dict[str, Any]] = {}
        for area in areas:
            area_stats[area.id] = {
                "area": area,
                "monthly": defaultdict(
                    lambda: {
                        "ship_ids": set(),
                        "catch_ids": set(),
                        "total_kg": 0.0,
                        "species_kg": defaultdict(float),
                        "gt_values": [],
                    }
                ),
                "ship_ids": set(),
                "catch_ids": set(),
                "total_kg": 0.0,
                "total_pnbp": 0.0,
                "species_kg": defaultdict(float),
                "month_kg": defaultdict(float),
            }

        details = (
            CatchDetail.objects.filter(wpp_id__in=area_stats.keys())
            .select_related("fish_catch", "fish_catch__ship", "fish_species")
        )

        for detail in details:
            stat = area_stats.get(detail.wpp_id)
            if not stat or not detail.fish_catch:
                continue

            fc = detail.fish_catch
            catch_dt: Optional[date] = getattr(fc, "catch_date", None)
            if not catch_dt:
                continue

            qty_kg = normalize_quantity_kg(detail.quantity, detail.unit)
            pnbp_val = float(detail.pnbp or 0.0)
            species_name = (
                detail.fish_species.name
                if detail.fish_species
                else "Ikan Tangkapan"
            )
            ship_id = fc.ship_id
            gt_val = (
                float(fc.ship.gross_tonnage)
                if getattr(fc, "ship", None) and fc.ship.gross_tonnage
                else 0.0
            )

            stat["ship_ids"].add(ship_id)
            stat["catch_ids"].add(fc.id)
            stat["total_kg"] += qty_kg
            stat["total_pnbp"] += pnbp_val
            stat["species_kg"][species_name] += qty_kg
            stat["month_kg"][catch_dt.month] += qty_kg

            ym_key = (catch_dt.year, catch_dt.month)
            m_bucket = stat["monthly"][ym_key]
            m_bucket["ship_ids"].add(ship_id)
            m_bucket["catch_ids"].add(fc.id)
            m_bucket["total_kg"] += qty_kg
            m_bucket["species_kg"][species_name] += qty_kg
            if gt_val > 0:
                m_bucket["gt_values"].append(gt_val)

        # Resolve active quota utilization for ships observed in each WPP
        all_ship_ids = set()
        for stat in area_stats.values():
            all_ship_ids.update(stat["ship_ids"])

        ship_quota_map: Dict[int, Tuple[float, float]] = {}
        if all_ship_ids:
            quotas = Quota.objects.filter(
                ship_id__in=all_ship_ids, is_active=True
            ).order_by("-year")
            for q in quotas:
                if q.ship_id not in ship_quota_map:
                    ship_quota_map[q.ship_id] = (
                        float(q.quota or 0.0),
                        float(q.remaining_quota or 0.0),
                    )

        for stat in area_stats.values():
            total_quota = 0.0
            total_remaining = 0.0
            for sid in stat["ship_ids"]:
                if sid in ship_quota_map:
                    q_tot, q_rem = ship_quota_map[sid]
                    total_quota += q_tot
                    total_remaining += q_rem

            stat["quota_utilization_pct"] = (
                round(((total_quota - total_remaining) / total_quota) * 100.0, 1)
                if total_quota > 0
                else 0.0
            )

        return areas, area_stats

    def _build_monthly_sequences(
        self, area_stats: Dict[int, Dict[str, Any]]
    ) -> Dict[int, List[Dict[str, Any]]]:
        """Convert grouped monthly buckets into chronological feature dictionaries."""
        sequences: Dict[int, List[Dict[str, Any]]] = {}
        for area_id, stat in area_stats.items():
            monthly_dict = stat["monthly"]
            rows: List[Dict[str, Any]] = []
            for year, month in sorted(monthly_dict.keys()):
                bucket = monthly_dict[(year, month)]
                trips = len(bucket["catch_ids"])
                ships = len(bucket["ship_ids"])
                total_kg = bucket["total_kg"]
                cpue = (total_kg / trips) if trips > 0 else 0.0
                avg_gt = (
                    sum(bucket["gt_values"]) / len(bucket["gt_values"])
                    if bucket["gt_values"]
                    else 30.0
                )
                rows.append(
                    {
                        "year": year,
                        "month": month,
                        "ships": float(ships),
                        "trips": float(trips),
                        "total_kg": float(total_kg),
                        "cpue": float(cpue),
                        "avg_gt": float(avg_gt),
                    }
                )
            sequences[area_id] = rows
        return sequences

    @staticmethod
    def _compose_feature_vector(
        area_id: int,
        target_month: int,
        prev_row: Dict[str, Any],
        prev2_row: Optional[Dict[str, Any]],
        rolling_window: List[Dict[str, Any]],
    ) -> List[float]:
        """Compose the 9-element numeric feature vector for a (WPP, month) step."""
        angle = 2.0 * math.pi * (target_month / 12.0)
        month_sin = math.sin(angle)
        month_cos = math.cos(angle)
        trips_momentum = prev_row["trips"] - (
            prev2_row["trips"] if prev2_row is not None else prev_row["trips"]
        )
        rolling_cpue_3m = (
            sum(r["cpue"] for r in rolling_window) / len(rolling_window)
            if rolling_window
            else prev_row["cpue"]
        )
        return [
            float(area_id),
            month_sin,
            month_cos,
            prev_row["ships"],
            prev_row["trips"],
            prev_row["cpue"],
            trips_momentum,
            rolling_cpue_3m,
            prev_row["avg_gt"],
        ]

    def _build_training_dataset(
        self, sequences: Dict[int, List[Dict[str, Any]]]
    ) -> Tuple[List[List[float]], List[float], List[float]]:
        """Generate supervised (X, y_trips, y_cpue) lag-transition pairs."""
        X_rows: List[List[float]] = []
        y_trips: List[float] = []
        y_cpue: List[float] = []

        for area_id, rows in sequences.items():
            if len(rows) < 2:
                continue
            for i in range(1, len(rows)):
                curr = rows[i]
                prev = rows[i - 1]
                prev2 = rows[i - 2] if i >= 2 else None
                window = rows[max(0, i - 3) : i]
                X_rows.append(
                    self._compose_feature_vector(
                        area_id=area_id,
                        target_month=int(curr["month"]),
                        prev_row=prev,
                        prev2_row=prev2,
                        rolling_window=window,
                    )
                )
                y_trips.append(curr["trips"])
                y_cpue.append(curr["cpue"])

        return X_rows, y_trips, y_cpue

    def _train_models(
        self,
        X_rows: List[List[float]],
        y_trips: List[float],
        y_cpue: List[float],
    ) -> Tuple[Any, Any, Dict[str, float]]:
        """Fit dual RandomForestRegressor estimators and extract averaged feature importances."""
        X_arr = np.asarray(X_rows, dtype=float)
        y_trips_arr = np.asarray(y_trips, dtype=float)
        y_cpue_arr = np.asarray(y_cpue, dtype=float)

        rf_trips = RandomForestRegressor(
            n_estimators=self.n_estimators,
            max_depth=self.max_depth,
            min_samples_leaf=self.min_samples_leaf,
            random_state=self.random_state,
        )
        rf_cpue = RandomForestRegressor(
            n_estimators=self.n_estimators,
            max_depth=self.max_depth,
            min_samples_leaf=self.min_samples_leaf,
            random_state=self.random_state,
        )

        rf_trips.fit(X_arr, y_trips_arr)
        rf_cpue.fit(X_arr, y_cpue_arr)

        importances: Dict[str, float] = {}
        for name, imp_t, imp_c in zip(
            FEATURE_NAMES,
            rf_trips.feature_importances_,
            rf_cpue.feature_importances_,
        ):
            importances[name] = round((float(imp_t) + float(imp_c)) / 2.0, 4)

        return rf_trips, rf_cpue, importances

    def run_forecast(
        self, reference_date: Optional[date] = None
    ) -> Dict[str, Any]:
        """
        Compute ranked WPP predictions with RandomForestRegressor when sufficient
        history exists, or deterministic CPUE + fleet-popularity fallback otherwise.
        """
        areas, area_stats = self._collect_database_metrics()
        if not areas:
            return {
                "method": "empty",
                "training_samples": 0,
                "feature_importances": {},
                "rankings": [],
            }

        sequences = self._build_monthly_sequences(area_stats)
        X_rows, y_trips, y_cpue = self._build_training_dataset(sequences)
        training_samples = len(X_rows)

        ref_dt = reference_date or timezone.now().date()
        target_next_month = (ref_dt.month % 12) + 1

        use_ml = HAS_SKLEARN and training_samples >= self.MIN_TRAINING_SAMPLES
        rf_trips = None
        rf_cpue = None
        feature_importances: Dict[str, float] = {}

        if use_ml:
            try:
                rf_trips, rf_cpue, feature_importances = self._train_models(
                    X_rows, y_trips, y_cpue
                )
            except Exception as exc:
                logger.warning("RandomForest WPP fallback triggered: %s", exc)
                use_ml = False

        method = "random_forest" if use_ml else "historical_aggregation_fallback"

        raw_predictions: Dict[int, Dict[str, Any]] = {}
        for area in areas:
            stat = area_stats[area.id]
            seq = sequences.get(area.id, [])
            total_kg = stat["total_kg"]
            trips_total = len(stat["catch_ids"])
            ships_total = len(stat["ship_ids"])

            if total_kg <= 0 or trips_total <= 0:
                raw_predictions[area.id] = {
                    "has_activity": False,
                    "pred_trips": 0.0,
                    "pred_cpue": 0.0,
                    "est_tons": 0.0,
                    "peak_months": "Belum ada data",
                    "dominant_species": "Belum ada data",
                }
                continue

            dominant_species = (
                max(stat["species_kg"].items(), key=lambda item: item[1])[0]
                if stat["species_kg"]
                else "Belum ada data"
            )
            emp_peak_month_num = (
                max(stat["month_kg"].items(), key=lambda item: item[1])[0]
                if stat["month_kg"]
                else target_next_month
            )

            if use_ml and rf_trips is not None and rf_cpue is not None and seq:
                latest_row = seq[-1]
                prev2_row = seq[-2] if len(seq) >= 2 else None
                window = seq[-3:]

                x_next = np.asarray(
                    [
                        self._compose_feature_vector(
                            area_id=area.id,
                            target_month=target_next_month,
                            prev_row=latest_row,
                            prev2_row=prev2_row,
                            rolling_window=window,
                        )
                    ],
                    dtype=float,
                )
                pred_trips = max(0.0, float(rf_trips.predict(x_next)[0]))
                pred_cpue = max(0.0, float(rf_cpue.predict(x_next)[0]))
                est_tons = round((pred_trips * pred_cpue) / 1000.0, 1)

                # Evaluate seasonal cycle across months 1..12 using learned RF
                month_matrix = np.asarray(
                    [
                        self._compose_feature_vector(
                            area_id=area.id,
                            target_month=m_num,
                            prev_row=latest_row,
                            prev2_row=prev2_row,
                            rolling_window=window,
                        )
                        for m_num in range(1, 13)
                    ],
                    dtype=float,
                )
                month_trips = rf_trips.predict(month_matrix)
                month_cpue = rf_cpue.predict(month_matrix)
                seasonal_scores = [
                    float(max(0.0, t)) * float(max(0.0, c))
                    for t, c in zip(month_trips, month_cpue)
                ]
                best_month_idx = int(np.argmax(seasonal_scores)) + 1
                peak_months = INDO_MONTHS.get(
                    best_month_idx, INDO_MONTHS[emp_peak_month_num]
                )
            else:
                distinct_months = max(len(seq), 1)
                pred_trips = float(trips_total) / distinct_months
                pred_cpue = total_kg / trips_total
                est_tons = round((total_kg / 1000.0) / distinct_months, 1)
                peak_months = INDO_MONTHS.get(emp_peak_month_num, "Belum ada data")

            raw_predictions[area.id] = {
                "has_activity": True,
                "pred_trips": pred_trips,
                "pred_cpue": pred_cpue,
                "est_tons": est_tons,
                "peak_months": peak_months,
                "dominant_species": dominant_species,
                "ships_total": ships_total,
                "trips_total": trips_total,
            }

        active_preds = [p for p in raw_predictions.values() if p["has_activity"]]
        max_trips = max([p["pred_trips"] for p in active_preds], default=0.0) or 1.0
        max_cpue = max([p["pred_cpue"] for p in active_preds], default=0.0) or 1.0

        results: List[Dict[str, Any]] = []
        for area in areas:
            stat = area_stats[area.id]
            pred = raw_predictions[area.id]
            wpp_code = clean_wpp_code(area.code)

            if pred["has_activity"]:
                pop_score = (pred["pred_trips"] / max_trips) * 100.0
                cpue_score = (pred["pred_cpue"] / max_cpue) * 100.0
                score = round(0.5 * pop_score + 0.5 * cpue_score, 1)

                level = (
                    "Sangat Tinggi"
                    if score >= 80
                    else "Tinggi"
                    if score >= 50
                    else "Sedang"
                )
                status_color = (
                    "emerald"
                    if score >= 80
                    else "blue"
                    if score >= 50
                    else "amber"
                )
                if use_ml:
                    reason = (
                        f"Prediksi Random Forest: ~{pred['pred_trips']:.1f} trip/bln & "
                        f"{pred['pred_cpue']:,.0f} kg/trip ({pred['ships_total']} kapal aktif, "
                        f"dominan {pred['dominant_species']})."
                    )
                else:
                    reason = (
                        f"{pred['trips_total']} trip dari {pred['ships_total']} kapal "
                        f"(rata-rata {pred['pred_cpue']:,.0f} kg/trip), "
                        f"didominasi {pred['dominant_species']}."
                    )
            else:
                score = 0.0
                level = "Belum Ada Data"
                status_color = "slate"
                reason = "Belum ada aktivitas penangkapan yang tercatat di wilayah ini."

            results.append(
                {
                    "wpp_code": wpp_code,
                    "wpp_name": area.nama,
                    "ocean": area.deskripsi
                    or f"Wilayah Pengelolaan Perikanan {wpp_code}",
                    "score": score,
                    "level": level,
                    "status_color": status_color,
                    "dominant_species": pred["dominant_species"],
                    "peak_months": pred["peak_months"],
                    "estimated_monthly_tonnage": pred["est_tons"],
                    "quota_utilization_pct": stat["quota_utilization_pct"],
                    "recommendation_reason": reason,
                    "prediction_method": method,
                    "active_ships_count": len(stat["ship_ids"]),
                    "trips_count": len(stat["catch_ids"]),
                    "predicted_cpue_kg": round(pred["pred_cpue"], 1),
                }
            )

        results.sort(
            key=lambda x: (
                x["score"],
                x["estimated_monthly_tonnage"],
            ),
            reverse=True,
        )

        return {
            "method": method,
            "training_samples": training_samples,
            "feature_importances": feature_importances,
            "rankings": results,
        }
