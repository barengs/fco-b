from decimal import Decimal
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from .models import SmartScale
from .application.iot_device_service import SmartScaleApplicationService


class SmartScaleSecurityTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.service = SmartScaleApplicationService()
        self.scale = SmartScale.objects.create(
            device_id="SCALE-TEST-01",
            name="Timbangan Uji",
            port_name="Pelabuhan Benoa",
            is_active=True
        )

    def test_unregistered_device_rejected(self):
        """Pastikan perangkat tidak terdaftar ditolak (mencegah rogue device creation)."""
        success, res_data, code = self.service.record_weight(
            device_id="ROGUE-DEVICE-99",
            weight=Decimal("25.50"),
            api_key="any_key"
        )
        self.assertFalse(success)
        self.assertEqual(code, 404)
        self.assertIn("belum terdaftar", res_data.get('error', ''))

    def test_registered_device_invalid_api_key_rejected(self):
        """Pastikan perangkat terdaftar dengan API key salah ditolak."""
        success, res_data, code = self.service.record_weight(
            device_id="SCALE-TEST-01",
            weight=Decimal("25.50"),
            api_key="wrong_secret_key"
        )
        self.assertFalse(success)
        self.assertEqual(code, 403)
        self.assertIn("tidak sesuai", res_data.get('error', ''))

    def test_registered_device_valid_api_key_accepted(self):
        """Pastikan perangkat terdaftar dengan API key benar diterima."""
        success, res_data, code = self.service.record_weight(
            device_id="SCALE-TEST-01",
            weight=Decimal("25.50"),
            api_key=self.scale.api_key
        )
        self.assertTrue(success)
        self.assertEqual(code, 201)
        self.assertEqual(res_data['status'], 'success')

    def test_deactivated_device_rejected(self):
        """Pastikan perangkat nonaktif ditolak."""
        self.scale.is_active = False
        self.scale.save()

        success, res_data, code = self.service.record_weight(
            device_id="SCALE-TEST-01",
            weight=Decimal("25.50"),
            api_key=self.scale.api_key
        )
        self.assertFalse(success)
        self.assertEqual(code, 403)
        self.assertIn("dinonaktifkan", res_data.get('error', ''))

    def test_endpoint_unregistered_device_404(self):
        """Pengujian melalui REST endpoint /api/iot/receive-weight/"""
        url = "/api/iot/receive-weight/"
        res = self.client.post(url, {
            "device_id": "ROGUE-DEVICE-99",
            "weight": 50.0
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_endpoint_valid_device_with_header_201(self):
        """Pengujian melalui REST endpoint dengan X-Device-Token header"""
        url = "/api/iot/receive-weight/"
        res = self.client.post(
            url,
            {"device_id": "SCALE-TEST-01", "weight": 42.5},
            format='json',
            HTTP_X_DEVICE_TOKEN=self.scale.api_key
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

    def test_save_catch_ton_unit_quota_check_atomic_and_prevents_replay(self):
        from decimal import Decimal
        from django.utils import timezone
        from rest_framework import status
        from rest_framework.test import APIClient
        from blockchain.models import FishCatchTransaction
        from catches.models import FishCatch
        from fish.models import FishSpecies
        from iot_scales.models import ScaleReading
        from owners.models import CustomUser, Owner
        from ships.models import Quota, Ship

        owner = Owner.objects.create(full_name="Pemilik IoT", owner_type="individual")
        ship = Ship.objects.create(name="KM IoT", registration_number="REG-IOT-TON-01", owner=owner)
        quota = Quota.objects.create(
            ship=ship,
            year=timezone.localdate().year,
            quota=Decimal("3000.00"),
            remaining_quota=Decimal("1500.00"),
        )
        species = FishSpecies.objects.create(name="Tongkol IoT")
        reading = ScaleReading.objects.create(
            scale=self.scale,
            device_id=self.scale.device_id,
            weight=Decimal("2.00"),
            unit="ton",
        )
        admin_user = CustomUser.objects.create_user(
            username="iot_admin_tester",
            password="Password123!",
            role="admin",
            is_staff=True,
        )
        admin_client = APIClient()
        admin_client.force_authenticate(user=admin_user)

        before_catches = FishCatch.objects.count()
        fail_res = admin_client.post(
            "/api/iot/save-catch/",
            {
                "reading_id": str(reading.id),
                "ship_registration_number": ship.registration_number,
                "fish_species_id": species.id,
            },
            format="json",
        )
        self.assertEqual(fail_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(FishCatch.objects.count(), before_catches)
        reading.refresh_from_db()
        quota.refresh_from_db()
        self.assertEqual(reading.status, "pending")
        self.assertEqual(quota.remaining_quota, Decimal("1500.00"))

        quota.remaining_quota = Decimal("3000.00")
        quota.save(update_fields=["remaining_quota"])

        ok_res = admin_client.post(
            "/api/iot/save-catch/",
            {
                "reading_id": str(reading.id),
                "ship_registration_number": ship.registration_number,
                "fish_species_id": species.id,
            },
            format="json",
        )
        self.assertIn(ok_res.status_code, (status.HTTP_200_OK, status.HTTP_201_CREATED))
        reading.refresh_from_db()
        quota.refresh_from_db()
        self.assertEqual(reading.status, "saved")
        self.assertEqual(quota.remaining_quota, Decimal("1000.00"))
        self.assertEqual(FishCatchTransaction.objects.filter(fish_catch_id=reading.fish_catch_id).count(), 1)

        replay_res = admin_client.post(
            "/api/iot/save-catch/",
            {
                "reading_id": str(reading.id),
                "ship_registration_number": ship.registration_number,
                "fish_species_id": species.id,
            },
            format="json",
        )
        self.assertEqual(replay_res.status_code, status.HTTP_400_BAD_REQUEST)
