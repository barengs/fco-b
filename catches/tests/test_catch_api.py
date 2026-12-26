"""API endpoint tests for the catches app."""

from datetime import date
from decimal import Decimal

from django.apps import apps
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

User = get_user_model()


class FishCatchAPITestCase(TestCase):
    """Test cases for FishCatch API endpoints"""

    def setUp(self):
        self.client = APIClient()

        # Create test user
        self.user = User.objects.create_user(
            username='testuser',
            password='testpass123'
        )

        # Create test dependencies
        Ship = apps.get_model('ships', 'Ship')
        Owner = apps.get_model('owners', 'Owner')
        Captain = apps.get_model('owners', 'Captain')

        # Create owner and link to test user
        self.owner = Owner.objects.create(
            full_name='Test Owner',
            owner_type='individual'
        )
        self.user.owner = self.owner
        self.user.save(update_fields=['owner'])

        # Create captain
        self.captain = Captain.objects.create(
            full_name='Test Captain',
            license_number='CAPT123456',
            owner=self.owner
        )

        # Create ship
        self.ship = Ship.objects.create(
            name='Test Ship',
            registration_number='SHIP123',
            owner=self.owner,
            captain=self.captain
        )

    def test_list_fish_catches_unauthenticated(self):
        """Test that unauthenticated users cannot list fish catches without login"""
        response = self.client.get(reverse('fishcatch-list'))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_create_fish_catch_authenticated(self):
        """Test that authenticated users can create fish catches"""
        self.client.force_authenticate(user=self.user)

        data = {
            'ship': self.ship.registration_number,
            'catch_date': '2024-01-15',
            'catch_type': 'pelagic',
            'location_latitude': '-6.2088',
            'location_longitude': '106.8456',
            'description': 'Test catch via API'
        }

        response = self.client.post(reverse('fishcatch-list'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # Verify the catch was created
        FishCatch = apps.get_model('catches', 'FishCatch')
        catch = FishCatch.objects.get(description='Test catch via API')
        self.assertEqual(catch.ship, self.ship)
        self.assertEqual(catch.catch_date, date(2024, 1, 15))

    def test_create_fish_catch_unauthenticated(self):
        """Test that unauthenticated users cannot create fish catches"""
        data = {
            'ship': self.ship.registration_number,
            'catch_date': '2024-01-15',
            'catch_type': 'pelagic',
            'location_latitude': '-6.2088',
            'location_longitude': '106.8456',
            'description': 'Test catch via API'
        }

        response = self.client.post(reverse('fishcatch-list'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class FishCatchWithDetailsAPITestCase(TestCase):
    """Test cases for FishCatchWithDetails API endpoints"""

    def setUp(self):
        self.client = APIClient()

        # Create test user
        self.user = User.objects.create_user(
            username='testuser',
            password='testpass123'
        )

        # Create test dependencies
        Ship = apps.get_model('ships', 'Ship')
        Owner = apps.get_model('owners', 'Owner')
        Captain = apps.get_model('owners', 'Captain')
        FishSpecies = apps.get_model('fish', 'FishSpecies')

        # Create owner and link to test user
        self.owner = Owner.objects.create(
            full_name='Test Owner',
            owner_type='individual'
        )
        self.user.owner = self.owner
        self.user.save(update_fields=['owner'])

        # Create captain
        self.captain = Captain.objects.create(
            full_name='Test Captain',
            license_number='CAPT123456',
            owner=self.owner
        )

        # Create ship
        self.ship = Ship.objects.create(
            name='Test Ship',
            registration_number='SHIP123',
            owner=self.owner,
            captain=self.captain
        )

        # Create fish species
        self.fish_species1 = FishSpecies.objects.create(
            name='Tuna Sirip Kuning',
            scientific_name='Thunnus albacares'
        )

        self.fish_species2 = FishSpecies.objects.create(
            name='Ikan Kakap',
            scientific_name='Lutjanus campechanus'
        )

    def test_create_fish_catch_with_details_authenticated(self):
        """Test creating fish catch with details via API"""
        self.client.force_authenticate(user=self.user)

        data = {
            'ship': self.ship.registration_number,
            'catch_date': '2024-01-15',
            'catch_type': 'pelagic',
            'location_latitude': '-6.2088',
            'location_longitude': '106.8456',
            'description': 'Test catch with details',
            'catch_details': [
                {
                    'fish_species': self.fish_species1.id,
                    'quantity': '150.50',
                    'unit': 'kg',
                    'value': '750000.00',
                    'notes': 'Good catch'
                },
                {
                    'fish_species': self.fish_species2.id,
                    'quantity': '75.25',
                    'unit': 'kg',
                    'value': '375000.00',
                    'notes': 'Medium catch'
                }
            ]
        }

        response = self.client.post(reverse('fishcatch-with-details-list'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # Verify the catch and details were created
        FishCatch = apps.get_model('catches', 'FishCatch')
        CatchDetail = apps.get_model('catches', 'CatchDetail')

        catch = FishCatch.objects.get(description='Test catch with details')
        self.assertEqual(catch.ship, self.ship)

        details = CatchDetail.objects.filter(fish_catch=catch)
        self.assertEqual(details.count(), 2)

        # Check first detail
        detail1 = details.filter(fish_species=self.fish_species1).first()
        self.assertEqual(detail1.quantity, Decimal('150.50'))
        self.assertEqual(detail1.unit, 'kg')
        self.assertEqual(detail1.value, Decimal('750000.00'))
        self.assertEqual(detail1.notes, 'Good catch')

    def test_download_template(self):
        """Test downloading CSV template"""
        response = self.client.get(reverse('fishcatch-with-details-download-template'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('attachment; filename="catch_data_import_template.csv"', response['Content-Disposition'])

        # Check CSV content uses ID-based reference columns
        content = response.content.decode('utf-8')
        self.assertIn('ship_id', content)
        self.assertIn('fish_species_id', content)
        self.assertIn('wpp_id', content)
        self.assertNotIn('fish_species_name', content)

    def test_quota_exceeded_rolls_back_catch_and_blockchain(self):
        from decimal import Decimal
        from django.utils import timezone
        from blockchain.models import BlockchainBlock
        from catches.models import FishCatch
        from ships.models import Quota

        Quota.objects.create(
            ship=self.ship,
            year=timezone.localdate().year,
            quota=Decimal("100.00"),
            remaining_quota=Decimal("100.00"),
        )
        self.client.force_authenticate(user=self.user)
        before_catches = FishCatch.objects.count()
        before_blocks = BlockchainBlock.objects.count()

        res = self.client.post(
            "/api/catches/fish-catches-with-details/",
            {
                "ship": self.ship.registration_number,
                "catch_date": str(timezone.localdate()),
                "catch_type": "pelagic",
                "location_latitude": "-6.10",
                "location_longitude": "106.80",
                "catch_details": [
                    {
                        "fish_species": self.fish_species1.id,
                        "quantity": "150.00",
                        "unit": "kg",
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(FishCatch.objects.count(), before_catches)
        self.assertEqual(BlockchainBlock.objects.count(), before_blocks)

    def test_ton_unit_normalization_quota_and_single_blockchain_record(self):
        from decimal import Decimal
        from django.utils import timezone
        from blockchain.models import BlockchainBlock, FishCatchTransaction
        from catches.application.dashboard_service import get_owner_dashboard_summary
        from ships.models import Quota

        quota = Quota.objects.create(
            ship=self.ship,
            year=timezone.localdate().year,
            quota=Decimal("5000.00"),
            remaining_quota=Decimal("5000.00"),
        )
        self.client.force_authenticate(user=self.user)
        before_blocks = BlockchainBlock.objects.count()

        res = self.client.post(
            "/api/catches/fish-catches-with-details/",
            {
                "ship": self.ship.registration_number,
                "catch_date": str(timezone.localdate()),
                "catch_type": "pelagic",
                "location_latitude": "-6.10",
                "location_longitude": "106.80",
                "catch_details": [
                    {
                        "fish_species": self.fish_species1.id,
                        "quantity": "1.50",
                        "unit": "ton",
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        quota.refresh_from_db()
        self.assertEqual(quota.remaining_quota, Decimal("3500.00"))
        self.assertEqual(BlockchainBlock.objects.count(), before_blocks + 1)
        self.assertEqual(FishCatchTransaction.objects.filter(fish_catch_id=res.data["id"]).count(), 1)

        summary = get_owner_dashboard_summary(self.user)
        self.assertEqual(summary["kpi"]["total_volume_kg"], 1500.0)

    def test_pnbp_predict_forbidden_for_owner(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.post("/api/catches/pnbp/predict/", {}, format="json")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_import_km_maritim_3_month_csv_enables_cold_start_prediction(self):
        import csv
        import io
        from decimal import Decimal
        from pathlib import Path
        from django.contrib.auth import get_user_model
        from catches.models import CatchDetail
        from fish.models import FishSpecies
        from regions.models import FishingArea
        from ships.models import Quota, Ship

        area = FishingArea.objects.create(nama="WPPNRI 712", code="712")
        sp_tongkol = FishSpecies.objects.create(name="Tongkol Sample")
        sp_cakalang = FishSpecies.objects.create(name="Cakalang Sample")
        sp_tenggiri = FishSpecies.objects.create(name="Tenggiri Sample")
        UserModel = get_user_model()
        admin_user = UserModel.objects.create_user(
            username="csv_admin_maritim",
            password="Password123!",
            role="admin",
            is_staff=True,
        )
        ship = Ship.objects.create(
            name="KM Maritim",
            registration_number="REG-9999",
            gross_tonnage=Decimal("60.00"),
            wpp=area,
            active=True,
        )
        quota = Quota.objects.create(
            ship=ship,
            year=2026,
            quota=Decimal("10000.00"),
            remaining_quota=Decimal("10000.00"),
        )

        csv_path = (
            Path(__file__).resolve().parents[2]
            / "data"
            / "samples"
            / "catch_data_km_maritim_3_months.csv"
        )
        raw_text = csv_path.read_text(encoding="utf-8")
        reader = csv.DictReader(io.StringIO(raw_text))
        self.assertEqual(
            reader.fieldnames,
            [
                "ship_id",
                "catch_date",
                "catch_type",
                "location_latitude",
                "location_longitude",
                "description",
                "fish_species_id",
                "quantity",
                "unit",
                "value",
                "notes",
                "wpp_id",
            ],
        )

        species_id_map = {
            "2": str(sp_tongkol.id),
            "3": str(sp_cakalang.id),
            "4": str(sp_tenggiri.id),
        }
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=reader.fieldnames)
        writer.writeheader()
        for row in reader:
            row["ship_id"] = str(ship.id)
            row["fish_species_id"] = species_id_map[row["fish_species_id"]]
            row["wpp_id"] = str(area.id)
            writer.writerow(row)

        self.client.force_authenticate(user=admin_user)
        imp_res = self.client.post(
            "/api/catches/fish-catches-with-details/import_csv/",
            {"csv_data": buf.getvalue(), "dry_run": False},
            format="json",
        )
        self.assertEqual(imp_res.status_code, status.HTTP_200_OK, imp_res.data)
        self.assertEqual(imp_res.data["error_count"], 0, imp_res.data)
        self.assertEqual(imp_res.data["success_count"], 6)

        quota.refresh_from_db()
        self.assertEqual(quota.remaining_quota, Decimal("5800.00"))
        self.assertEqual(CatchDetail.objects.filter(fish_catch__ship=ship, wpp=area).count(), 12)

        pred_res = self.client.post(
            "/api/ships/predict-quota/",
            {
                "ship_registration_number": "REG-9999",
                "prediction_months": 12,
                "epoch_level": 2,
                "model_type": "compare",
            },
            format="json",
        )
        self.assertEqual(pred_res.status_code, status.HTTP_200_OK, pred_res.data)
        self.assertTrue(pred_res.data["is_cold_start"])
        self.assertEqual(pred_res.data["historical_months_count"], 3)
        self.assertEqual(
            pred_res.data["evaluation_metrics"]["evaluation_mode"],
            "cold_start_no_holdout",
        )

    def test_catch_csv_id_import_fallback_and_invalid_id_errors(self):
        from decimal import Decimal
        from django.contrib.auth import get_user_model
        from catches.models import CatchDetail
        from regions.models import FishingArea
        from ships.models import Ship

        area = FishingArea.objects.create(nama="WPPNRI 711", code="711")
        ship = Ship.objects.create(
            name="KM ID Test",
            registration_number="REG-ID-01",
            gross_tonnage=Decimal("45.00"),
            wpp=area,
            active=True,
        )
        UserModel = get_user_model()
        admin_user = UserModel.objects.create_user(
            username="csv_admin_id_check",
            password="Password123!",
            role="admin",
            is_staff=True,
        )
        self.client.force_authenticate(user=admin_user)

        valid_csv = (
            "ship_id,catch_date,catch_type,location_latitude,location_longitude,description,fish_species_id,quantity,unit,value,notes,wpp_id\n"
            f"{ship.id},2026-10-10,pelagic,-5.90,106.10,Fallback WPP,{self.fish_species1.id},100,kg,2500000,Segar,\n"
        )
        dry_res = self.client.post(
            "/api/catches/fish-catches-with-details/import_csv/",
            {"csv_data": valid_csv, "dry_run": True},
            format="json",
        )
        self.assertEqual(dry_res.status_code, status.HTTP_200_OK, dry_res.data)
        self.assertEqual(dry_res.data["error_count"], 0, dry_res.data)
        self.assertEqual(dry_res.data["results"][0]["status"], "would_import")

        imp_res = self.client.post(
            "/api/catches/fish-catches-with-details/import_csv/",
            {"csv_data": valid_csv, "dry_run": False},
            format="json",
        )
        self.assertEqual(imp_res.status_code, status.HTTP_200_OK, imp_res.data)
        self.assertEqual(imp_res.data["success_count"], 1)
        detail = CatchDetail.objects.filter(fish_catch__ship=ship).get()
        self.assertEqual(detail.wpp_id, area.id)
        self.assertEqual(detail.fish_species_id, self.fish_species1.id)

        bad_csv = (
            "ship_id,catch_date,catch_type,location_latitude,location_longitude,description,fish_species_id,quantity,unit,value,notes,wpp_id\n"
            "9999,2026-10-10,pelagic,-5.90,106.10,Bad Ship,1,100,kg,2500000,,\n"
            f"{ship.id},2026-10-11,pelagic,-5.90,106.10,Bad Species,9999,100,kg,2500000,,\n"
            f"{ship.id},2026-10-12,pelagic,-5.90,106.10,Bad WPP,{self.fish_species1.id},100,kg,2500000,,9999\n"
        )
        bad_res = self.client.post(
            "/api/catches/fish-catches-with-details/import_csv/",
            {"csv_data": bad_csv, "dry_run": False},
            format="json",
        )
        self.assertEqual(bad_res.status_code, status.HTTP_200_OK, bad_res.data)
        self.assertEqual(bad_res.data["error_count"], 3)
        messages = [r["message"] for r in bad_res.data["results"]]
        self.assertTrue(any("Kapal dengan ID '9999'" in m for m in messages), messages)
        self.assertTrue(any("Spesies ikan dengan ID '9999'" in m for m in messages), messages)
        self.assertTrue(any("Wilayah WPP dengan ID '9999'" in m for m in messages), messages)

        legacy_csv = (
            "ship_registration,catch_date,catch_type,location_latitude,location_longitude,description,fish_species_name,quantity,unit,value,notes,wpp_name\n"
            "REG-ID-01,2026-10-15,pelagic,-5.91,106.11,Legacy Format,Tuna Sirip Kuning,50,kg,1200000,Legacy,711\n"
        )
        leg_res = self.client.post(
            "/api/catches/fish-catches-with-details/import_csv/",
            {"csv_data": legacy_csv, "dry_run": False},
            format="json",
        )
        self.assertEqual(leg_res.status_code, status.HTTP_200_OK, leg_res.data)
        self.assertEqual(leg_res.data["success_count"], 1, leg_res.data)
