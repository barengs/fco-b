"""
Historical Catch Data Provider & Synthesizer
Retrieves catch logs from the database or synthesizes cold-start baselines based on GT and seasonal cycles.
"""

import math
from collections import defaultdict
from datetime import datetime, timedelta
from typing import List, Optional, Tuple
from django.apps import apps


def _normalize_quantity_kg(quantity, unit: Optional[str]) -> float:
    qty = float(quantity or 0.0)
    unit_str = str(unit or "kg").strip().lower()
    if unit_str in ("ton", "tons", "tonnes", "t"):
        return qty * 1000.0
    return qty


def _iter_month_range(start_ym: Tuple[int, int], end_ym: Tuple[int, int]):
    year, month = start_ym
    while (year, month) <= end_ym:
        yield (year, month)
        month += 1
        if month > 12:
            month = 1
            year += 1


def get_historical_catch_series(
    ship_registration_number: str, months_back: int = 36
) -> Tuple[List[float], Optional[object], int, List[str]]:
    """
    Retrieve normalized monthly catch totals (kg) on a continuous calendar grid
    (filling quiet zero-catch months) along with starting month (1-12) and 'YYYY-MM' labels.
    """
    try:
        Ship = apps.get_model("ships", "Ship")
        CatchDetail = apps.get_model("catches", "CatchDetail")

        ship = Ship._default_manager.get(registration_number=ship_registration_number)
        end_date = datetime.now().date()
        start_date = end_date - timedelta(days=months_back * 30)

        details = (
            CatchDetail.objects.filter(
                fish_catch__ship=ship,
                fish_catch__catch_date__gte=start_date,
                fish_catch__catch_date__lte=end_date,
            )
            .select_related("fish_catch")
            .order_by("fish_catch__catch_date")
        )

        monthly_buckets = defaultdict(float)
        for detail in details:
            catch_date = getattr(detail.fish_catch, "catch_date", None)
            if catch_date is None:
                continue
            ym = (catch_date.year, catch_date.month)
            monthly_buckets[ym] += _normalize_quantity_kg(detail.quantity, detail.unit)

        if not monthly_buckets:
            return [], ship, 1, []

        sorted_keys = sorted(monthly_buckets.keys())
        continuous_keys = list(_iter_month_range(sorted_keys[0], sorted_keys[-1]))
        catch_data = [round(float(monthly_buckets.get(k, 0.0)), 2) for k in continuous_keys]
        month_labels = [f"{y:04d}-{m:02d}" for y, m in continuous_keys]
        start_month = continuous_keys[0][1]

        return catch_data, ship, start_month, month_labels
    except Exception:
        return [], None, 1, []


def get_historical_catch_data(ship_registration_number, months_back=24):
    """
    Retrieve normalized monthly catch data (kg) for a ship (backward-compatible wrapper).
    """
    catch_data, ship, _, _ = get_historical_catch_series(
        ship_registration_number, months_back=months_back
    )
    return catch_data, ship


def synthesize_seasonal_baseline(ship, historical_data=None, last_month: Optional[int] = None):
    """
    Synthesizes a 24-month seasonal baseline reflecting Indonesian maritime cycles
    when historical catch data is insufficient (< 7 months), calendar-aligned to last_month.
    """
    gt = float(getattr(ship, 'gross_tonnage', 0) or 50.0)
    existing_mean = (sum(historical_data) / len(historical_data)) if historical_data else (gt * 20.0)
    base_monthly = max(existing_mean, 800.0)

    # Seasonal factors for Jan..Dec (peak in Apr-May & Sep-Oct)
    seasonal_factors = [0.85, 0.90, 1.10, 1.25, 1.20, 0.95, 0.80, 0.75, 1.15, 1.30, 1.10, 0.90]
    anchor_month = last_month if (last_month and 1 <= last_month <= 12) else 12
    synthesized = []
    for i in range(24):
        cal_month_idx = (anchor_month - 1 - (23 - i)) % 12
        factor = seasonal_factors[cal_month_idx]
        noise = 1.0 + 0.05 * math.sin(i * 1.5)
        synthesized.append(round(base_monthly * factor * noise, 2))

    if historical_data:
        hist_list = list(historical_data)[-24:]
        synthesized = synthesized[:-len(hist_list)] + hist_list

    return synthesized
