from decimal import Decimal
from django.apps import apps
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from admin_module.menu_catalog import ensure_canonical_menus_and_roles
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


class ShipOwnerScopingTests(TestCase):
    def setUp(self):
        Role = apps.get_model("admin_module", "Role")
        Menu = apps.get_model("admin_module", "Menu")
        RoleMenu = apps.get_model("admin_module", "RoleMenu")
        ensure_canonical_menus_and_roles(role_model=Role, menu_model=Menu)

        owner_role = Role.objects.get(name="owner")
        fleet_menu = Menu.objects.get(url="/owner/fleet")
        RoleMenu.objects.create(
            role=owner_role,
            menu=fleet_menu,
            can_view=True,
            can_create=True,
            can_edit=True,
            can_delete=False,
        )

        self.superadmin = CustomUser.objects.create_user(
            username="ship_scope_sa",
            email="ship_scope_sa@fishpro.id",
            password="Password123!",
            role="superadmin",
            is_superuser=True,
            is_staff=True,
        )
        # Create owner_user_2 BEFORE self.owner_1 so owner_1.id collides with owner_user_2.id
        # to verify /by_owner/ never leaks another owner's ships via owner__user_id.
        self.owner_user_2 = CustomUser.objects.create_user(
            username="owner_dua",
            email="owner_dua@fishpro.id",
            password="Password123!",
            role="owner",
        )
        self.owner_user_1 = CustomUser.objects.create_user(
            username="owner_satu",
            email="owner_satu@fishpro.id",
            password="Password123!",
            role="owner",
        )
        # Create dummy owner first so self.owner_1 gets the exact same PK as self.owner_user_2.id,
        # verifying /by_owner/ never leaks owner_2's ships via owner__user_id collision.
        Owner.objects.create(full_name="Pemilik Placeholder", owner_type="individual")
        self.owner_1 = Owner.objects.create(
            full_name="Pemilik Satu",
            owner_type="individual",
        )
        self.owner_2 = Owner.objects.create(
            full_name="Pemilik Dua",
            owner_type="company",
        )
        self.assertEqual(self.owner_1.id, self.owner_user_2.id)
        self.owner_user_1.owner = self.owner_1
        self.owner_user_1.save(update_fields=["owner"])
        self.owner_user_2.owner = self.owner_2
        self.owner_user_2.save(update_fields=["owner"])

        self.captain_1 = Captain.objects.create(
            full_name="Capt. Milik Satu",
            license_number="LIC-OWN-01",
            owner=self.owner_1,
        )
        self.captain_2 = Captain.objects.create(
            full_name="Capt. Milik Dua",
            license_number="LIC-OWN-02",
            owner=self.owner_2,
        )
        self.captain_2_free = Captain.objects.create(
            full_name="Capt. Milik Dua Bebas",
            license_number="LIC-OWN-02B",
            owner=self.owner_2,
        )
        self.captain_user = CustomUser.objects.create_user(
            username="cap_scope_user",
            email="cap_scope@fishpro.id",
            password="Password123!",
            role="captain",
        )
        self.captain_1.user = self.captain_user
        self.captain_1.save(update_fields=["user"])

        self.regulator_user = CustomUser.objects.create_user(
            username="reg_scope_user",
            email="reg_scope@fishpro.id",
            password="Password123!",
            role="regulator",
        )

        self.ship_1 = Ship.objects.create(
            name="KM Milik Satu",
            registration_number="REG-OWN-101",
            owner=self.owner_1,
            captain=self.captain_1,
            gross_tonnage=Decimal("40.00"),
        )
        self.ship_2 = Ship.objects.create(
            name="KM Milik Dua",
            registration_number="REG-OWN-202",
            owner=self.owner_2,
            captain=self.captain_2,
            gross_tonnage=Decimal("75.00"),
        )

        self.owner1_client = APIClient()
        self.owner1_client.force_authenticate(user=self.owner_user_1)

    def test_owner_queries_only_return_own_ships_including_by_owner_collision(self):
        list_res = self.owner1_client.get("/api/ships/ships/")
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        rows = list_res.data["results"] if isinstance(list_res.data, dict) else list_res.data
        self.assertEqual([s["id"] for s in rows], [self.ship_1.id])

        by_owner_res = self.owner1_client.get(
            f"/api/ships/ships/by_owner/?owner_id={self.owner_1.id}"
        )
        self.assertEqual(by_owner_res.status_code, status.HTTP_200_OK)
        self.assertEqual([s["id"] for s in by_owner_res.data], [self.ship_1.id])

        cross_owner_res = self.owner1_client.get(
            f"/api/ships/ships/by_owner/?owner_id={self.owner_2.id}"
        )
        self.assertEqual(cross_owner_res.status_code, status.HTTP_403_FORBIDDEN)

        other_ship_res = self.owner1_client.get(f"/api/ships/ships/{self.ship_2.id}/")
        self.assertEqual(other_ship_res.status_code, status.HTTP_404_NOT_FOUND)

    def test_owner_create_and_update_enforce_own_ownership_and_block_spoofing(self):
        # 1. Create without owner field -> bound automatically to owner_1
        create_own = self.owner1_client.post(
            "/api/ships/ships/",
            {
                "name": "KM Tambahan Satu",
                "registration_number": "REG-OWN-103",
                "gross_tonnage": "45.00",
            },
            format="json",
        )
        self.assertEqual(create_own.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_own.data["owner"], self.owner_1.id)

        # 2. Attempt to create ship assigned to owner_2 -> blocked (403)
        spoof_owner = self.owner1_client.post(
            "/api/ships/ships/",
            {
                "name": "KM Bajak Owner",
                "registration_number": "REG-OWN-999",
                "owner": self.owner_2.id,
                "gross_tonnage": "50.00",
            },
            format="json",
        )
        self.assertEqual(spoof_owner.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Ship.objects.filter(registration_number="REG-OWN-999").exists())

        # 3. Attempt to assign unassigned captain owned by owner_2 -> blocked (403)
        spoof_captain = self.owner1_client.post(
            "/api/ships/ships/",
            {
                "name": "KM Bajak Nahkoda",
                "registration_number": "REG-OWN-998",
                "captain": self.captain_2_free.id,
                "gross_tonnage": "50.00",
            },
            format="json",
        )
        self.assertEqual(spoof_captain.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Ship.objects.filter(registration_number="REG-OWN-998").exists())

        # 4. Attempt PATCH transfer ownership to owner_2 -> blocked (403)
        transfer_res = self.owner1_client.patch(
            f"/api/ships/ships/{self.ship_1.id}/",
            {"owner": self.owner_2.id},
            format="json",
        )
        self.assertEqual(transfer_res.status_code, status.HTTP_403_FORBIDDEN)
        self.ship_1.refresh_from_db()
        self.assertEqual(self.ship_1.owner_id, self.owner_1.id)

        # 5. PATCH sending owner=None preserves owner_1 while updating allowed fields
        keep_owner_res = self.owner1_client.patch(
            f"/api/ships/ships/{self.ship_1.id}/",
            {"owner": None, "home_port": "Pelabuhan Benoa"},
            format="json",
        )
        self.assertEqual(keep_owner_res.status_code, status.HTTP_200_OK)
        self.ship_1.refresh_from_db()
        self.assertEqual(self.ship_1.owner_id, self.owner_1.id)
        self.assertEqual(self.ship_1.home_port, "Pelabuhan Benoa")

        # 6. Captain without owner record cannot create ships
        cap_client = APIClient()
        cap_client.force_authenticate(user=self.captain_user)
        cap_create = cap_client.post(
            "/api/ships/ships/",
            {"name": "KM Captain", "registration_number": "REG-CAP-FAIL"},
            format="json",
        )
        self.assertEqual(cap_create.status_code, status.HTTP_403_FORBIDDEN)

    def test_import_ships_restricted_to_admin_and_superadmin(self):
        csv_payload = {
            "csv_data": (
                "name,registration_number,length,width,gross_tonnage,year_built,home_port,active\n"
                "KM Impor Valid,REG-IMP-001,18,5,42,2021,Bitung,true\n"
            )
        }

        owner_imp = self.owner1_client.post("/api/ships/ships/import_ships/", csv_payload, format="json")
        self.assertEqual(owner_imp.status_code, status.HTTP_403_FORBIDDEN)

        cap_client = APIClient()
        cap_client.force_authenticate(user=self.captain_user)
        cap_imp = cap_client.post("/api/ships/ships/import_ships/", csv_payload, format="json")
        self.assertEqual(cap_imp.status_code, status.HTTP_403_FORBIDDEN)

        reg_client = APIClient()
        reg_client.force_authenticate(user=self.regulator_user)
        reg_imp = reg_client.post("/api/ships/ships/import_ships/", csv_payload, format="json")
        self.assertEqual(reg_imp.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Ship.objects.filter(registration_number="REG-IMP-001").exists())

        sa_client = APIClient()
        sa_client.force_authenticate(user=self.superadmin)
        sa_imp = sa_client.post("/api/ships/ships/import_ships/", csv_payload, format="json")
        self.assertEqual(sa_imp.status_code, status.HTTP_200_OK)
        self.assertEqual(sa_imp.data["created"], 1)
        self.assertTrue(Ship.objects.filter(registration_number="REG-IMP-001").exists())
