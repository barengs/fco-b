"""
Unit and API tests for Ships quota prediction, comparison, and domain policies.
"""

from datetime import date
from decimal import Decimal
import math

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from catches.models import CatchDetail, FishCatch
from fish.models import FishSpecies
from owners.models import CustomUser
from ships.application.quota_service import QuotaApplicationService
from ships.domain.quota_policy import QuotaPolicy
from ships.models import Quota, Ship


class QuotaPolicyTestCase(TestCase):
    def test_quota_policy_calculations(self):
        comp = QuotaPolicy.evaluate_compliance(1000, 200)
        self.assertEqual(comp["remaining_quota_kg"], 800.0)
        self.assertEqual(comp["remaining_percentage"], 80.0)
        self.assertEqual(comp["status"], "Aman")

        status_warn = QuotaPolicy.determine_status(1000, 700)
        self.assertEqual(status_warn, "Waspada")

        status_crit = QuotaPolicy.determine_status(1000, 900)
        self.assertEqual(status_crit, "Kritis")


class QuotaApplicationServiceTestCase(TestCase):
    def setUp(self):
        self.service = QuotaApplicationService()
        self.ship = Ship.objects.create(
            name="KM Laut Biru",
            registration_number="REG-TEST-001",
            gross_tonnage=Decimal("50.0"),
            active=True,
        )
        self.species = FishSpecies.objects.create(
            name="Tenggiri Uji",
            scientific_name="Scomberomorus commerson",
        )
        self.regulator = CustomUser.objects.create_user(
            username="reg_quota_test",
            email="reg_quota_test@fishpro.id",
            password="Password123!",
            role="regulator",
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.regulator)

    def _seed_monthly_catches(
        self,
        months_count: int,
        unit: str = "kg",
        skip_offsets: set[int] | None = None,
    ):
        today = date.today()
        base_total_months = today.year * 12 + (today.month - 1)
        skip_offsets = skip_offsets or set()
        for offset in range(months_count, 0, -1):
            if offset in skip_offsets:
                continue
            target_total = base_total_months - offset
            year, month_zero = divmod(target_total, 12)
            catch_dt = date(year, month_zero + 1, 15)
            seasonal = 1.0 + 0.25 * math.sin(2 * math.pi * (catch_dt.month / 12.0))
            trend_drift = (months_count - offset) * 4.5
            qty = round(1100.0 * seasonal + trend_drift, 2)
            if unit == "ton":
                qty = round(qty / 1000.0, 4)
            fc = FishCatch.objects.create(
                ship=self.ship,
                catch_date=catch_dt,
                catch_type="pelagic",
                location_latitude=Decimal("-8.740000"),
                location_longitude=Decimal("115.200000"),
            )
            CatchDetail.objects.create(
                fish_catch=fc,
                fish_species=self.species,
                quantity=Decimal(str(qty)),
                unit=unit,
            )

    def test_assign_manual_quota_creates_and_updates(self):
        res = self.service.assign_manual_quota(
            ship_registration_number="REG-TEST-001",
            year=2026,
            quota_amount=50000.0,
        )
        self.assertEqual(res["status_code"], 200)
        self.assertEqual(res["data"]["quota_amount"], 50000.0)

        quota = Quota.objects.get(ship=self.ship, year=2026)
        self.assertEqual(float(quota.quota), 50000.0)
        self.assertEqual(float(quota.remaining_quota), 50000.0)

        res_update = self.service.assign_manual_quota(
            ship_registration_number="REG-TEST-001",
            year=2026,
            quota_amount=60000.0,
        )
        self.assertEqual(res_update["status_code"], 200)
        quota.refresh_from_db()
        self.assertEqual(float(quota.quota), 60000.0)

    def test_predict_quota_not_found_ship(self):
        res = self.service.predict_quota_for_ship(
            ship_registration_number="NON-EXISTENT",
            prediction_months=12,
        )
        self.assertEqual(res["status_code"], 404)
        self.assertIn("tidak ditemukan", res["error"])

    def test_predict_quota_models_and_compare_api_with_full_history(self):
        self._seed_monthly_catches(30)

        for model_type in ("stl_catboost", "tcn", "lstm"):
            res = self.client.post(
                "/api/ships/predict-quota/",
                {
                    "ship_registration_number": self.ship.registration_number,
                    "prediction_months": 6,
                    "epoch_level": 2,
                    "model_type": model_type,
                },
                format="json",
            )
            self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
            self.assertEqual(res.data["model_type"], model_type)
            self.assertFalse(res.data["is_cold_start"])
            self.assertEqual(len(res.data["predictions"]), 6)
            self.assertEqual(len(res.data["lstm_predictions"]), 6)
            self.assertEqual(len(res.data["nsga_optimized"]), 6)
            self.assertEqual(res.data["evaluation_metrics"]["evaluation_mode"], "temporal_holdout")
            self.assertGreater(res.data["recommended_quota"], 0)
            self.assertGreater(res.data["recommended_monthly_quota"], 0)

        compare_res = self.client.post(
            "/api/ships/predict-quota/",
            {
                "ship_registration_number": self.ship.registration_number,
                "prediction_months": 12,
                "epoch_level": 2,
                "model_type": "compare",
            },
            format="json",
        )
        self.assertEqual(compare_res.status_code, status.HTTP_200_OK, compare_res.data)
        self.assertEqual(compare_res.data["model_type"], "compare")
        self.assertEqual(len(compare_res.data["comparison_results"]), 3)
        models_returned = [item["model"] for item in compare_res.data["comparison_results"]]
        self.assertEqual(models_returned, ["stl_catboost", "tcn", "lstm"])
        self.assertIn(compare_res.data["best_model"], ("stl_catboost", "tcn", "lstm"))

    def test_predict_quota_rejects_insufficient_catch_history_under_3_months(self):
        for months_count in (0, 2):
            FishCatch.objects.filter(ship=self.ship).delete()
            if months_count > 0:
                self._seed_monthly_catches(months_count)
            res = self.client.post(
                "/api/ships/predict-quota/",
                {
                    "ship_registration_number": self.ship.registration_number,
                    "prediction_months": 12,
                    "epoch_level": 2,
                    "model_type": "compare",
                },
                format="json",
            )
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST, res.data)
            self.assertIn("minimal 3 bulan", res.data["error"])

    def test_predict_quota_cold_start_compare_mode(self):
        self._seed_monthly_catches(3)

        res = self.client.post(
            "/api/ships/predict-quota/",
            {
                "ship_registration_number": self.ship.registration_number,
                "prediction_months": 12,
                "epoch_level": 2,
                "model_type": "compare",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
        self.assertTrue(res.data["is_cold_start"])
        self.assertEqual(res.data["historical_months_count"], 3)
        self.assertIsNone(res.data.get("best_model"))
        self.assertEqual(
            res.data["evaluation_metrics"]["evaluation_mode"],
            "cold_start_no_holdout",
        )
        self.assertEqual(len(res.data["comparison_results"]), 3)
        self.assertEqual(len(res.data["nsga_optimized"]), 12)

    def test_stl_catboost_handles_constant_deseasonalized_target(self):
        from ships.infrastructure.ml import STLCatBoostQuotaPredictor

        pure_periodic = [
            round(1000.0 + 200.0 * math.sin(2 * math.pi * ((m % 12) / 12.0)), 2)
            for m in range(28)
        ]
        predictor = STLCatBoostQuotaPredictor(lookback_months=6)
        fit_res = predictor.fit(pure_periodic, epoch_level=2, start_month=1)
        self.assertTrue(fit_res["trained"])
        preds = predictor.predict(pure_periodic, steps=6)
        self.assertEqual(len(preds), 6)
        self.assertTrue(all(p > 0 for p in preds))

    def test_predict_quota_intermediate_months_compare_mode(self):
        for months_count in (7, 8, 10):
            FishCatch.objects.filter(ship=self.ship).delete()
            self._seed_monthly_catches(months_count)
            res = self.client.post(
                "/api/ships/predict-quota/",
                {
                    "ship_registration_number": self.ship.registration_number,
                    "prediction_months": 6,
                    "epoch_level": 2,
                    "model_type": "compare",
                },
                format="json",
            )
            self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
            self.assertFalse(res.data["is_cold_start"])
            self.assertEqual(res.data["historical_months_count"], months_count)
            self.assertEqual(
                res.data["evaluation_metrics"]["evaluation_mode"],
                "insufficient_for_holdout",
            )
            self.assertEqual(len(res.data["comparison_results"]), 3)
            self.assertEqual(len(res.data["nsga_optimized"]), 6)

    def test_historical_catch_series_fills_calendar_gaps_and_normalizes_ton_unit(self):
        from ships.infrastructure.ml.data_generator import (
            get_historical_catch_data,
            get_historical_catch_series,
        )

        self._seed_monthly_catches(6, unit="ton", skip_offsets={3, 4})
        series, ship_obj, start_month, labels = get_historical_catch_series(
            self.ship.registration_number,
            months_back=12,
        )
        self.assertEqual(ship_obj, self.ship)
        self.assertEqual(len(series), 6)
        self.assertEqual(len(labels), 6)
        self.assertGreaterEqual(start_month, 1)
        self.assertLessEqual(start_month, 12)
        self.assertEqual(series[2], 0.0)
        self.assertEqual(series[3], 0.0)
        self.assertGreater(series[0], 500.0)
        self.assertGreater(series[5], 500.0)

        compat_data, compat_ship = get_historical_catch_data(
            self.ship.registration_number,
            months_back=12,
        )
        self.assertEqual(compat_ship, self.ship)
        self.assertEqual(compat_data, series)
