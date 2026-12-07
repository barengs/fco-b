"""Unit and integration tests for PNBP domain rules and WPP potential forecasting."""

from datetime import date
from decimal import Decimal

from django.apps import apps
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

User = get_user_model()


class PnbpRulesTestCase(TestCase):
    """Unit tests for PNBP domain rules conforming to PP 85/2021."""

    def test_determine_tariff_rate(self):
        from catches.domain.pnbp_rules import PnbpRules
        # GT <= 60 -> 0.05
        self.assertEqual(PnbpRules.determine_tariff_rate(30), Decimal('0.05'))
        self.assertEqual(PnbpRules.determine_tariff_rate(60), Decimal('0.05'))
        # GT > 60 -> 0.10
        self.assertEqual(PnbpRules.determine_tariff_rate(61), Decimal('0.10'))
        self.assertEqual(PnbpRules.determine_tariff_rate(120), Decimal('0.10'))

    def test_calculate_catch_pnbp(self):
        from catches.domain.pnbp_rules import PnbpRules
        # 100 kg * Rp 20.000 * 5% = Rp 100.000
        pnbp = PnbpRules.calculate_catch_pnbp(100, 0.05, 20000.0)
        self.assertEqual(pnbp, Decimal('100000.00'))

        # Zero quantity returns 0.00
        self.assertEqual(PnbpRules.calculate_catch_pnbp(0), Decimal('0.00'))

    def test_calculate_production_value(self):
        from catches.domain.pnbp_rules import PnbpRules
        val = PnbpRules.calculate_production_value(50, 18000.0)
        self.assertEqual(val, Decimal('900000.00'))


class WppPotentialPredictorTestCase(TestCase):
    """Tests for RandomForestRegressor WPP potential forecasting and fallback logic."""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='wpp_tester',
            password='testpass123'
        )
        Owner = apps.get_model('owners', 'Owner')
        Captain = apps.get_model('owners', 'Captain')
        Ship = apps.get_model('ships', 'Ship')
        FishingArea = apps.get_model('regions', 'FishingArea')
        FishSpecies = apps.get_model('fish', 'FishSpecies')

        self.owner = Owner.objects.create(
            full_name='Pemilik Uji',
            owner_type='company'
        )
        self.captain = Captain.objects.create(
            full_name='Nahkoda Uji',
            license_number='CAPT-WPP-01',
            owner=self.owner
        )
        self.ship1 = Ship.objects.create(
            name='KM Samudera I',
            registration_number='REG-WPP-01',
            owner=self.owner,
            captain=self.captain,
            gross_tonnage=Decimal('120.00'),
        )
        self.ship2 = Ship.objects.create(
            name='KM Samudera II',
            registration_number='REG-WPP-02',
            owner=self.owner,
            gross_tonnage=Decimal('60.00'),
        )
        self.area_571 = FishingArea.objects.create(
            nama='WPP 571',
            code='571',
            deskripsi='Selat Malaka dan Laut Andaman'
        )
        self.area_712 = FishingArea.objects.create(
            nama='WPP 712',
            code='712',
            deskripsi='Laut Jawa'
        )
        self.area_573 = FishingArea.objects.create(
            nama='WPP 573',
            code='573',
            deskripsi='Samudera Hindia Selatan Jawa'
        )
        self.species_tuna = FishSpecies.objects.create(
            name='Tuna Sirip Kuning',
            scientific_name='Thunnus albacares'
        )
        self.species_cakalang = FishSpecies.objects.create(
            name='Cakalang',
            scientific_name='Katsuwonus pelamis'
        )

    def test_empty_database_cold_start_returns_zero_scores(self):
        from catches.application.wpp_potential_service import WppPotentialService

        summary = WppPotentialService().get_forecast_summary(reference_date=date(2026, 4, 15))
        self.assertEqual(summary['prediction_method'], 'historical_aggregation_fallback')
        self.assertEqual(summary['training_samples'], 0)
        self.assertEqual(len(summary['rankings']), 3)
        for item in summary['rankings']:
            self.assertEqual(item['score'], 0.0)
            self.assertEqual(item['level'], 'Belum Ada Data')
            self.assertEqual(item['peak_months'], 'Belum ada data')

    def test_fallback_handles_units_and_quota_utilization(self):
        from catches.application.wpp_potential_service import WppPotentialService

        Quota = apps.get_model('ships', 'Quota')
        FishCatch = apps.get_model('catches', 'FishCatch')
        CatchDetail = apps.get_model('catches', 'CatchDetail')

        Quota.objects.create(
            ship=self.ship1,
            year=2026,
            quota=Decimal('10000.00'),
            remaining_quota=Decimal('4000.00'),
            is_active=True,
        )

        c1 = FishCatch.objects.create(
            ship=self.ship1,
            catch_date=date(2026, 4, 10),
            catch_type='pelagic',
            location_latitude=Decimal('3.500000'),
            location_longitude=Decimal('98.500000'),
        )
        CatchDetail.objects.create(
            fish_catch=c1,
            fish_species=self.species_tuna,
            wpp=self.area_571,
            quantity=Decimal('2.00'),
            unit='ton',
            pnbp=Decimal('1500000.00'),
        )

        summary = WppPotentialService().get_forecast_summary(reference_date=date(2026, 4, 20))
        self.assertEqual(summary['prediction_method'], 'historical_aggregation_fallback')
        top = summary['top_recommendation']
        self.assertEqual(top['wpp_code'], '571')
        self.assertEqual(top['score'], 100.0)
        self.assertEqual(top['quota_utilization_pct'], 60.0)
        self.assertEqual(top['estimated_monthly_tonnage'], 2.0)

    def test_random_forest_model_and_api_endpoint_with_multi_month_history(self):
        from catches.application.wpp_potential_service import WppPotentialService
        from catches.infrastructure.wpp_potential_predictor import FEATURE_NAMES

        FishCatch = apps.get_model('catches', 'FishCatch')
        CatchDetail = apps.get_model('catches', 'CatchDetail')

        # Seed 5 consecutive months across 2 active WPPs (>= 8 lag samples)
        months = [1, 2, 3, 4, 5]
        for idx, m in enumerate(months):
            # WPP 571 grows sharply in popularity & CPUE (peak in month 5)
            num_trips_571 = 2 + idx
            for trip_i in range(num_trips_571):
                ship = self.ship1 if trip_i % 2 == 0 else self.ship2
                fc = FishCatch.objects.create(
                    ship=ship,
                    catch_date=date(2026, m, min(28, 3 + trip_i * 3)),
                    catch_type='pelagic',
                    location_latitude=Decimal('4.000000'),
                    location_longitude=Decimal('99.000000'),
                )
                CatchDetail.objects.create(
                    fish_catch=fc,
                    fish_species=self.species_tuna,
                    wpp=self.area_571,
                    quantity=Decimal(str(800 + idx * 350)),
                    unit='kg',
                )

            # WPP 712 remains low-volume steady (1 trip/month)
            fc_low = FishCatch.objects.create(
                ship=self.ship2,
                catch_date=date(2026, m, 15),
                catch_type='demersal',
                location_latitude=Decimal('-6.200000'),
                location_longitude=Decimal('110.500000'),
            )
            CatchDetail.objects.create(
                fish_catch=fc_low,
                fish_species=self.species_cakalang,
                wpp=self.area_712,
                quantity=Decimal('300'),
                unit='kg',
            )

        summary = WppPotentialService().get_forecast_summary(reference_date=date(2026, 5, 25))
        self.assertEqual(summary['prediction_method'], 'random_forest')
        self.assertEqual(summary['training_samples'], 8)
        self.assertEqual(set(summary['feature_importances'].keys()), set(FEATURE_NAMES))

        rankings = summary['rankings']
        self.assertEqual(rankings[0]['wpp_code'], '571')
        self.assertGreater(rankings[0]['score'], rankings[1]['score'])
        self.assertEqual(rankings[-1]['wpp_code'], '573')
        self.assertEqual(rankings[-1]['score'], 0.0)

        # Verify endpoint response contract
        self.client.force_authenticate(user=self.user)
        response = self.client.get(reverse('dashboard-wpp-potential'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'success')
        self.assertEqual(response.data['prediction_method'], 'random_forest')
        self.assertEqual(response.data['top_recommendation']['wpp_code'], '571')
        self.assertEqual(len(response.data['rankings']), 3)
