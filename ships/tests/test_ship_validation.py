from decimal import Decimal
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from owners.models import Captain, CustomUser, Owner
from ships.models import Ship


class ShipValidationTests(TestCase):
    def setUp(self):
        self.superadmin = CustomUser.objects.create_user(
            username="ship_admin",
            email="ship_admin@fishpro.id",
            password="Password123!",
            role="superadmin",
            is_superuser=True,
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.superadmin)

        self.owner = Owner.objects.create(
            full_name="PT Armada Bahari",
            owner_type="company",
        )
        self.captain = Captain.objects.create(
            full_name="Capt. Hasan",
            license_number="LIC-SHP-01",
            owner=self.owner,
        )
        self.captain_free = Captain.objects.create(
            full_name="Capt. Dani",
            license_number="LIC-SHP-02",
            owner=self.owner,
        )

    def test_captain_cannot_be_assigned_to_two_active_ships(self):
        Ship.objects.create(
            name="KM Bahari Satu",
            registration_number="REG-VAL-01",
            owner=self.owner,
            captain=self.captain,
            gross_tonnage=Decimal("55.00"),
            active=True,
        )

        # Assigning already-assigned captain to a second active ship should fail
        res_conflict = self.client.post(
            "/api/ships/ships/",
            {
                "name": "KM Bahari Dua",
                "registration_number": "REG-VAL-02",
                "owner": self.owner.id,
                "captain": self.captain.id,
                "gross_tonnage": "60.00",
                "year_built": 2022,
                "active": True,
            },
            format="json",
        )
        self.assertEqual(res_conflict.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("captain", res_conflict.data)

        # Same owner CAN own a second ship when using an available captain
        res_ok = self.client.post(
            "/api/ships/ships/",
            {
                "name": "KM Bahari Dua",
                "registration_number": "REG-VAL-02",
                "owner": self.owner.id,
                "captain": self.captain_free.id,
                "gross_tonnage": "60.00",
                "year_built": 2022,
                "active": True,
            },
            format="json",
        )
        self.assertEqual(res_ok.status_code, status.HTTP_201_CREATED)

    def test_invalid_year_built_rejected_and_all_dropdown_endpoint_works(self):
        res_bad_year = self.client.post(
            "/api/ships/ships/",
            {
                "name": "KM Tahun Salah",
                "registration_number": "REG-YR-01",
                "owner": self.owner.id,
                "gross_tonnage": "30.00",
                "year_built": 1800,
            },
            format="json",
        )
        self.assertEqual(res_bad_year.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("year_built", res_bad_year.data)

        owners_all = self.client.get("/api/owners/owners/?all=true")
        self.assertEqual(owners_all.status_code, status.HTTP_200_OK)
        self.assertIsInstance(owners_all.data, list)
        self.assertEqual(len(owners_all.data), 1)

        captains_all = self.client.get("/api/owners/captains/?all=true")
        self.assertEqual(captains_all.status_code, status.HTTP_200_OK)
        self.assertIsInstance(captains_all.data, list)
        self.assertEqual(len(captains_all.data), 2)
