from datetime import date, timedelta
from decimal import Decimal
import json
from django.apps import apps
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from admin_module.menu_catalog import ensure_canonical_menus_and_roles
from blockchain.application.blockchain_service import BlockchainApplicationService
from blockchain.models import BlockchainBlock, FishCatchTransaction
from catches.models import CatchDetail, FishCatch
from fish.models import FishSpecies
from owners.models import Captain, CustomUser, Owner
from ships.models import Quota, Ship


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


class CaptainAndOwnerCrossModuleScopingTests(TestCase):
    def setUp(self):
        Role = apps.get_model("admin_module", "Role")
        Menu = apps.get_model("admin_module", "Menu")
        RoleMenu = apps.get_model("admin_module", "RoleMenu")
        ensure_canonical_menus_and_roles(role_model=Role, menu_model=Menu)

        captain_role = Role.objects.get(name="captain")
        cap_home_menu = Menu.objects.get(url="/captain")
        cap_ship_menu = Menu.objects.get(url="/captain/ship")
        cap_catch_menu = Menu.objects.get(url="/captain/catches")
        RoleMenu.objects.create(
            role=captain_role,
            menu=cap_home_menu,
            can_view=True,
            can_create=False,
            can_edit=False,
            can_delete=False,
        )
        RoleMenu.objects.create(
            role=captain_role,
            menu=cap_ship_menu,
            can_view=True,
            can_create=False,
            can_edit=False,
            can_delete=False,
        )
        RoleMenu.objects.create(
            role=captain_role,
            menu=cap_catch_menu,
            can_view=True,
            can_create=True,
            can_edit=False,
            can_delete=False,
        )

        self.owner_a = Owner.objects.create(full_name="Pemilik Alpha", owner_type="company")
        self.owner_b = Owner.objects.create(full_name="Pemilik Beta", owner_type="company")

        self.owner_a_user = CustomUser.objects.create_user(
            username="owner_alpha",
            email="alpha@fishpro.id",
            password="Password123!",
            role="owner",
            owner=self.owner_a,
        )

        self.captain_a = Captain.objects.create(
            full_name="Nahkoda Alpha",
            license_number="LIC-ALPHA-01",
            owner=self.owner_a,
        )
        self.captain_b = Captain.objects.create(
            full_name="Nahkoda Beta",
            license_number="LIC-BETA-01",
            owner=self.owner_b,
        )
        self.captain_a_user = CustomUser.objects.create_user(
            username="capt_alpha",
            email="capt_alpha@fishpro.id",
            password="Password123!",
            role="captain",
        )
        self.captain_a.user = self.captain_a_user
        self.captain_a.save(update_fields=["user"])

        self.captain_unlinked_user = CustomUser.objects.create_user(
            username="capt_unlinked",
            email="capt_unlinked@fishpro.id",
            password="Password123!",
            role="captain",
        )

        # Inactive historical ship + active ship for captain_a; active other ship for captain_b
        self.ship_a_old = Ship.objects.create(
            name="KM Alpha Lama",
            registration_number="REG-A-OLD",
            owner=self.owner_a,
            captain=self.captain_a,
            gross_tonnage=Decimal("30.00"),
            active=False,
        )
        self.ship_a = Ship.objects.create(
            name="KM Alpha Baru",
            registration_number="REG-A-01",
            owner=self.owner_a,
            captain=self.captain_a,
            gross_tonnage=Decimal("55.00"),
            active=True,
        )
        self.ship_b = Ship.objects.create(
            name="KM Beta Rahasia",
            registration_number="REG-B-01",
            owner=self.owner_b,
            captain=self.captain_b,
            gross_tonnage=Decimal("80.00"),
            active=True,
        )

        self.species = FishSpecies.objects.create(
            name="Cakalang",
            scientific_name="Katsuwonus pelamis",
        )

        recent_date_a = date.today() - timedelta(days=5)
        recent_date_b = date.today() - timedelta(days=3)

        self.catch_a = FishCatch.objects.create(
            ship=self.ship_a,
            catch_date=recent_date_a,
            catch_type="pelagic",
            location_latitude=Decimal("-6.100000"),
            location_longitude=Decimal("106.800000"),
        )
        CatchDetail.objects.create(
            fish_catch=self.catch_a,
            fish_species=self.species,
            quantity=Decimal("120.00"),
            unit="kg",
        )
        BlockchainApplicationService().record_catch_transaction(self.catch_a)

        self.catch_b = FishCatch.objects.create(
            ship=self.ship_b,
            catch_date=recent_date_b,
            catch_type="demersal",
            location_latitude=Decimal("-7.100000"),
            location_longitude=Decimal("112.700000"),
        )
        CatchDetail.objects.create(
            fish_catch=self.catch_b,
            fish_species=self.species,
            quantity=Decimal("900.00"),
            unit="kg",
        )

        # Only ship_b has a blockchain block right now
        self.block_b = BlockchainBlock.objects.create(
            data=json.dumps({"ship_registration": "REG-B-01", "ship_name": "KM Beta Rahasia"}),
            previous_hash="0" * 64,
            hash="b" * 64,
            nonce=1,
        )
        FishCatchTransaction.objects.create(
            fish_catch=self.catch_b,
            block=self.block_b,
            ship_registration_number=self.ship_b.registration_number,
            fishing_area_code="WPP-712",
            fish_species_code="FISH-1",
            fish_name=self.species.name,
            quantity=Decimal("900.00"),
            unit="kg",
            catch_date=self.catch_b.catch_date,
        )

        self.capt_client = APIClient()
        self.capt_client.force_authenticate(user=self.captain_a_user)

    def test_captain_profile_exposes_captain_id_and_dashboard_prefers_active_ship(self):
        Quota.objects.create(
            ship=self.ship_a,
            year=timezone.localdate().year,
            quota=Decimal("1000.00"),
            remaining_quota=Decimal("880.00"),
        )
        profile_res = self.capt_client.get("/api/auth/profile/")
        self.assertEqual(profile_res.status_code, status.HTTP_200_OK)
        self.assertEqual(profile_res.data["profile"]["captain_id"], self.captain_a.id)
        self.assertEqual(profile_res.data["profile"]["id"], self.captain_a.id)

        dash_res = self.capt_client.get("/api/dashboard/captain/")
        self.assertEqual(dash_res.status_code, status.HTTP_200_OK)
        self.assertEqual(dash_res.data["ship"]["id"], self.ship_a.id)
        self.assertEqual(dash_res.data["quota"]["used_quota_kg"], 120.0)
        # Captain dashboard last_block_hash must match ship_a's block, NOT later ship_b's block_b
        ship_a_block = (
            BlockchainBlock.objects.filter(transactions__fish_catch__ship=self.ship_a)
            .order_by("-index")
            .first()
        )
        self.assertIsNotNone(ship_a_block)
        self.assertEqual(dash_res.data["blockchain"]["last_block_hash"], ship_a_block.hash)
        self.assertNotEqual(dash_res.data["blockchain"]["last_block_hash"], self.block_b.hash)

        # Unlinked captain without a vessel sees no ship & None block hash
        unlinked_client = APIClient()
        unlinked_client.force_authenticate(user=self.captain_unlinked_user)
        unlinked_dash = unlinked_client.get("/api/dashboard/captain/")
        self.assertEqual(unlinked_dash.status_code, status.HTTP_200_OK)
        self.assertIsNone(unlinked_dash.data["ship"])
        self.assertIsNone(unlinked_dash.data["blockchain"]["last_block_hash"])

    def test_captain_only_sees_assigned_ships_catches_ai_recommendations_and_blockchain(self):
        # Ships list & by_captain
        ships_res = self.capt_client.get("/api/ships/ships/")
        self.assertEqual(ships_res.status_code, status.HTTP_200_OK)
        ship_rows = ships_res.data["results"] if isinstance(ships_res.data, dict) else ships_res.data
        self.assertEqual({s["id"] for s in ship_rows}, {self.ship_a_old.id, self.ship_a.id})
        self.assertNotIn(self.ship_b.id, [s["id"] for s in ship_rows])

        by_cap_own = self.capt_client.get(
            f"/api/ships/ships/by_captain/?captain_id={self.captain_a.id}"
        )
        self.assertEqual(by_cap_own.status_code, status.HTTP_200_OK)
        self.assertEqual({s["id"] for s in by_cap_own.data}, {self.ship_a_old.id, self.ship_a.id})

        by_cap_other = self.capt_client.get(
            f"/api/ships/ships/by_captain/?captain_id={self.captain_b.id}"
        )
        self.assertEqual(by_cap_other.status_code, status.HTTP_403_FORBIDDEN)

        other_detail = self.capt_client.get(f"/api/ships/ships/{self.ship_b.id}/")
        self.assertEqual(other_detail.status_code, status.HTTP_404_NOT_FOUND)

        # AI Recommendations must NOT leak ship_b
        ai_res = self.capt_client.get("/api/ships/ai-recommendations/")
        self.assertEqual(ai_res.status_code, status.HTTP_200_OK)
        self.assertEqual([r["ship_id"] for r in ai_res.data["results"]], [self.ship_a.id])

        # Predict quota blocked for other ship
        quota_other = self.capt_client.post(
            "/api/ships/predict-quota/",
            {"ship_registration_number": self.ship_b.registration_number},
            format="json",
        )
        self.assertEqual(quota_other.status_code, status.HTTP_403_FORBIDDEN)

        # Blockchain blocks & transactions scoped strictly to own ship (never includes ship_b)
        blocks_res = self.capt_client.get("/api/blockchain/blocks/")
        self.assertEqual(blocks_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(blocks_res.data), 1)
        self.assertIn(self.ship_a.registration_number, blocks_res.data[0]["data"])
        self.assertNotIn(self.ship_b.registration_number, blocks_res.data[0]["data"])

        tx_res = self.capt_client.get("/api/blockchain/transactions/")
        self.assertEqual(tx_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(tx_res.data), 1)
        self.assertEqual(tx_res.data[0]["ship_registration_number"], self.ship_a.registration_number)

        # Owner_a only sees ship_a's blockchain blocks/txs, never ship_b's
        owner_a_client = APIClient()
        owner_a_client.force_authenticate(user=self.owner_a_user)
        owner_a_blocks = owner_a_client.get("/api/blockchain/blocks/")
        self.assertEqual(owner_a_blocks.status_code, status.HTTP_200_OK)
        self.assertEqual(len(owner_a_blocks.data), 1)
        self.assertIn(self.ship_a.registration_number, owner_a_blocks.data[0]["data"])

        owner_a_ai = owner_a_client.get("/api/ships/ai-recommendations/")
        self.assertEqual(owner_a_ai.status_code, status.HTTP_200_OK)
        self.assertEqual([r["ship_id"] for r in owner_a_ai.data["results"]], [self.ship_a.id])

    def test_captain_and_owner_cannot_create_catches_for_other_ships_or_import_csv(self):
        # Captain can read ONLY catch_a
        list_res = self.capt_client.get("/api/catches/fish-catches/")
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        rows = list_res.data["results"] if isinstance(list_res.data, dict) else list_res.data
        self.assertEqual([r["id"] for r in rows], [self.catch_a.id])

        # Captain CANNOT create catch on ship_b
        spoof_catch = self.capt_client.post(
            "/api/catches/fish-catches-with-details/",
            {
                "ship": self.ship_b.registration_number,
                "catch_date": str(date.today()),
                "catch_type": "pelagic",
                "location_latitude": "-6.10",
                "location_longitude": "106.80",
                "catch_details": [
                    {
                        "fish_species": self.species.id,
                        "quantity": "50.00",
                        "unit": "kg",
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(spoof_catch.status_code, status.HTTP_403_FORBIDDEN)

        # Captain CAN create catch on own ship_a
        own_catch = self.capt_client.post(
            "/api/catches/fish-catches-with-details/",
            {
                "ship": self.ship_a.registration_number,
                "catch_date": str(date.today()),
                "catch_type": "pelagic",
                "location_latitude": "-6.10",
                "location_longitude": "106.80",
                "catch_details": [
                    {
                        "fish_species": self.species.id,
                        "quantity": "25.00",
                        "unit": "kg",
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(own_catch.status_code, status.HTTP_201_CREATED)

        # Now blockchain endpoints return ship_a's transactions/blocks only, never ship_b's
        cap_tx = self.capt_client.get("/api/blockchain/transactions/")
        self.assertEqual(cap_tx.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(cap_tx.data), 2)
        self.assertTrue(
            all(tx["ship_registration_number"] == self.ship_a.registration_number for tx in cap_tx.data)
        )

        cap_blocks = self.capt_client.get("/api/blockchain/blocks/")
        self.assertEqual(cap_blocks.status_code, status.HTTP_200_OK)
        self.assertTrue(
            all(self.ship_b.registration_number not in blk["data"] for blk in cap_blocks.data)
        )

        # Unlinked captain sees 0 ships, 0 catches, 0 blockchain blocks
        unlinked_client = APIClient()
        unlinked_client.force_authenticate(user=self.captain_unlinked_user)
        unlinked_ships = unlinked_client.get("/api/ships/ships/")
        self.assertEqual(unlinked_ships.status_code, status.HTTP_200_OK)
        u_rows = unlinked_ships.data["results"] if isinstance(unlinked_ships.data, dict) else unlinked_ships.data
        self.assertEqual(u_rows, [])
        self.assertEqual(unlinked_client.get("/api/blockchain/blocks/").data, [])

        # Bulk CSV catch import blocked for captain & owner
        csv_body = {"csv_data": "ship_registration,catch_date\nREG-B-01,2026-06-06\n"}
        self.assertEqual(
            self.capt_client.post("/api/catches/fish-catches-with-details/import_csv/", csv_body, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        owner_a_client = APIClient()
        owner_a_client.force_authenticate(user=self.owner_a_user)
        self.assertEqual(
            owner_a_client.post("/api/catches/fish-catches-with-details/import_csv/", csv_body, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_captain_ownership_idor_blocked_and_clear_existing_safeguard(self):
        owner_a_client = APIClient()
        owner_a_client.force_authenticate(user=self.owner_a_user)
        idor_res = owner_a_client.post(
            "/api/owners/captains/",
            {
                "full_name": "Nahkoda Spoof",
                "license_number": "LIC-SPOOF-99",
                "owner": self.owner_b.id,
            },
            format="json",
        )
        self.assertEqual(idor_res.status_code, status.HTTP_403_FORBIDDEN)

        admin_user = CustomUser.objects.create_user(
            username="ship_admin_csv_guard",
            password="Password123!",
            role="admin",
            is_staff=True,
        )
        admin_client = APIClient()
        admin_client.force_authenticate(user=admin_user)
        wipe_res = admin_client.post(
            "/api/ships/ships/import_ships/",
            {
                "csv_data": "name,registration_number\nKM Safe,REG-SAFE-01\n",
                "clear_existing": True,
            },
            format="json",
        )
        self.assertEqual(wipe_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(Ship.objects.filter(id=self.ship_a.id).exists())

    def test_ship_wpp_assignment_csv_import_and_dashboard_fallback(self):
        from catches.application.dashboard_service import get_regulator_dashboard_summary
        from regions.models import FishingArea
        from ships.models import Quota

        area = FishingArea.objects.create(nama="Laut Jawa", code="WPP-712")
        admin_user = CustomUser.objects.create_user(
            username="ship_wpp_admin",
            password="Password123!",
            role="admin",
            is_staff=True,
        )
        admin_client = APIClient()
        admin_client.force_authenticate(user=admin_user)

        create_res = admin_client.post(
            "/api/ships/ships/",
            {
                "name": "KM Nusantara WPP",
                "registration_number": "REG-WPP-01",
                "gross_tonnage": "65.00",
                "wpp": area.id,
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED, create_res.data)
        self.assertEqual(create_res.data["wpp"], area.id)
        self.assertEqual(create_res.data["wpp_code"], "WPP-712")
        self.assertEqual(create_res.data["wpp_name"], "Laut Jawa")

        ship_obj = Ship.objects.get(registration_number="REG-WPP-01")
        Quota.objects.create(
            ship=ship_obj,
            year=timezone.localdate().year,
            quota=Decimal("10000.00"),
            remaining_quota=Decimal("10000.00"),
        )
        radar = get_regulator_dashboard_summary()["vessels_radar"]
        matched = next(v for v in radar if v["reg"] == "REG-WPP-01")
        self.assertEqual(matched["wpp_code"], "WPP-712")

        csv_res = admin_client.post(
            "/api/ships/ships/import_ships/",
            {
                "csv_data": f"name,registration_number,gross_tonnage,wpp_id\nKM CSV WPP,REG-WPP-02,55,{area.id}\n"
            },
            format="json",
        )
        self.assertEqual(csv_res.status_code, status.HTTP_200_OK, csv_res.data)
        self.assertEqual(Ship.objects.get(registration_number="REG-WPP-02").wpp_id, area.id)
