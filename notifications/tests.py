from datetime import date
from decimal import Decimal
from django.test import TestCase
from rest_framework.test import APIClient

from blockchain.models import BlockchainBlock
from catches.models import CatchDetail, FishCatch
from fish.models import FishSpecies
from owners.models import Captain, CustomUser, Owner
from ships.models import Quota, Ship
from .models import Notification


class NotificationSystemTests(TestCase):
    def setUp(self):
        self.owner_profile = Owner.objects.create(
            full_name="PT Samudra Jaya",
            owner_type="company",
            email="owner@samudra.id",
        )
        self.owner_user = CustomUser.objects.create_user(
            username="owner_samudra",
            password="Password123!",
            role="owner",
            owner=self.owner_profile,
        )

        self.captain_user = CustomUser.objects.create_user(
            username="kapten_budi",
            password="Password123!",
            role="captain",
        )
        self.captain_profile = Captain.objects.create(
            full_name="Kapten Budi",
            license_number="SIKPI-001",
            owner=self.owner_profile,
            user=self.captain_user,
        )

        self.superadmin_user = CustomUser.objects.create_user(
            username="super_admin",
            password="Password123!",
            role="superadmin",
            is_superuser=True,
        )

        self.species = FishSpecies.objects.create(
            name="Tuna Sirip Kuning",
            scientific_name="Thunnus albacares",
        )

        with self.captureOnCommitCallbacks(execute=True):
            self.ship = Ship.objects.create(
                name="KM Bintang Laut",
                registration_number="REG-9901",
                owner=self.owner_profile,
                captain=self.captain_profile,
                gross_tonnage=Decimal("45.00"),
                active=True,
            )

    def test_captain_assignment_notifies_captain(self):
        notifs = Notification.objects.filter(recipient=self.captain_user, category="fleet")
        self.assertEqual(notifs.count(), 1)
        self.assertIn("KM Bintang Laut", notifs.first().message)

    def test_catch_and_low_quota_generate_natural_role_notifications(self):
        with self.captureOnCommitCallbacks(execute=True):
            Quota.objects.create(
                ship=self.ship,
                year=2026,
                quota=Decimal("1000.00"),
                remaining_quota=Decimal("100.00"),
                is_active=True,
            )
            catch = FishCatch.objects.create(
                ship=self.ship,
                catch_date=date(2026, 12, 1),
                catch_type="pelagic",
                location_latitude=Decimal("-8.123456"),
                location_longitude=Decimal("115.123456"),
            )
            CatchDetail.objects.create(
                fish_catch=catch,
                fish_species=self.species,
                quantity=Decimal("420.00"),
                unit="kg",
                pnbp=Decimal("500000.00"),
            )

        owner_catch_notif = Notification.objects.filter(
            recipient=self.owner_user, category="catch"
        ).first()
        self.assertIsNotNone(owner_catch_notif)
        self.assertIn("baru bongkar 420 kg", owner_catch_notif.message)

        captain_catch_notif = Notification.objects.filter(
            recipient=self.captain_user, category="catch"
        ).first()
        self.assertIsNotNone(captain_catch_notif)
        self.assertIn("sudah masuk laporan", captain_catch_notif.message)

        # Low quota (10%) alerts owner, captain, and superadmin
        self.assertTrue(
            Notification.objects.filter(recipient=self.owner_user, category="quota").exists()
        )
        self.assertTrue(
            Notification.objects.filter(recipient=self.captain_user, category="quota").exists()
        )
        self.assertTrue(
            Notification.objects.filter(recipient=self.superadmin_user, category="quota").exists()
        )

    def test_blockchain_mismatch_only_notifies_governance_roles(self):
        # Create two blocks with broken previous_hash so chain is invalid
        BlockchainBlock.objects.create(
            data="genesis",
            previous_hash="0" * 64,
            hash="a" * 64,
        )
        BlockchainBlock.objects.create(
            data="tampered",
            previous_hash="wrong_hash",
            hash="b" * 64,
        )

        owner_client = APIClient()
        owner_client.force_authenticate(user=self.owner_user)
        res_owner = owner_client.get("/api/notifications/")
        self.assertEqual(res_owner.status_code, 200)
        self.assertFalse(
            any(item["category"] == "blockchain" for item in res_owner.data["results"])
        )

        admin_client = APIClient()
        admin_client.force_authenticate(user=self.superadmin_user)
        res_admin = admin_client.get("/api/notifications/")
        self.assertEqual(res_admin.status_code, 200)
        self.assertTrue(
            any(item["category"] == "blockchain" for item in res_admin.data["results"])
        )

    def test_mark_read_and_read_all_endpoints(self):
        notif = Notification.objects.create(
            recipient=self.owner_user,
            title="Test",
            message="Pesan uji",
            category="catch",
        )
        client = APIClient()
        client.force_authenticate(user=self.owner_user)

        res_list = client.get("/api/notifications/")
        self.assertEqual(res_list.status_code, 200)
        self.assertGreaterEqual(res_list.data["unread_count"], 1)

        res_read = client.post(f"/api/notifications/{notif.id}/read/")
        self.assertEqual(res_read.status_code, 200)
        notif.refresh_from_db()
        self.assertTrue(notif.is_read)

        res_all = client.post("/api/notifications/read-all/")
        self.assertEqual(res_all.status_code, 200)
        self.assertEqual(res_all.data["unread_count"], 0)

    def test_quota_added_and_increased_notify_owner_and_captain(self):
        with self.captureOnCommitCallbacks(execute=True):
            quota = Quota.objects.create(
                ship=self.ship,
                year=2026,
                quota=Decimal("5000.00"),
                remaining_quota=Decimal("5000.00"),
                is_active=True,
            )

        owner_new = Notification.objects.filter(
            recipient=self.owner_user, category="quota", title="Kuota baru ditambahkan"
        ).first()
        captain_new = Notification.objects.filter(
            recipient=self.captain_user, category="quota", title="Kuota baru untuk kapal"
        ).first()
        self.assertIsNotNone(owner_new)
        self.assertIsNotNone(captain_new)
        self.assertIn("5 ton", owner_new.message)
        self.assertIn("5 ton", captain_new.message)

        with self.captureOnCommitCallbacks(execute=True):
            quota.quota = Decimal("8000.00")
            quota.remaining_quota = Decimal("8000.00")
            quota.save()

        owner_added = Notification.objects.filter(
            recipient=self.owner_user, category="quota", title="Kuota kapal ditambah"
        ).first()
        captain_added = Notification.objects.filter(
            recipient=self.captain_user, category="quota", title="Kuota kapal ditambah"
        ).first()
        self.assertIsNotNone(owner_added)
        self.assertIsNotNone(captain_added)
        self.assertIn("3 ton", owner_added.message)
        self.assertIn("8 ton", owner_added.message)
        self.assertIn("3 ton", captain_added.message)

    def test_search_delete_one_and_clear_all_notifications(self):
        n1 = Notification.objects.create(
            recipient=self.owner_user,
            title="Kuota menipis",
            message="Sisa kuota kapal 500 kg.",
            category="quota",
            dedupe_key="quota-low-test",
        )
        n2 = Notification.objects.create(
            recipient=self.owner_user,
            title="Tangkapan tercatat",
            message="200 kg Tuna Sirip Kuning tercatat.",
            category="catch",
            is_read=True,
        )
        other_user_notif = Notification.objects.create(
            recipient=self.captain_user,
            title="Peringatan lain",
            message="Jangan terhapus oleh pemilik.",
            category="fleet",
        )

        client = APIClient()
        client.force_authenticate(user=self.owner_user)

        # Search filter works
        search_res = client.get("/api/notifications/?search=Tuna")
        self.assertEqual(search_res.status_code, 200)
        self.assertEqual(len(search_res.data["results"]), 1)
        self.assertEqual(search_res.data["results"][0]["id"], n2.id)

        # Dismiss one unread notification -> decrements unread_count and hides from list
        del_res = client.delete(f"/api/notifications/{n1.id}/")
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(del_res.data["unread_count"], 0)
        n1.refresh_from_db()
        self.assertTrue(n1.is_dismissed)
        self.assertTrue(n1.is_read)

        # Live sync dedupe respects dismissed record (never resurfaces)
        after_list = client.get("/api/notifications/")
        self.assertFalse(any(item["id"] == n1.id for item in after_list.data["results"]))

        # Clear all notifications for current user only
        n3 = Notification.objects.create(
            recipient=self.owner_user,
            title="Kapal siap berlayar",
            message="Kapal sudah memiliki nahkoda aktif.",
            category="fleet",
        )
        clear_res = client.delete("/api/notifications/clear/")
        self.assertEqual(clear_res.status_code, 200)
        self.assertEqual(clear_res.data["unread_count"], 0)
        n2.refresh_from_db()
        n3.refresh_from_db()
        other_user_notif.refresh_from_db()
        self.assertTrue(n2.is_dismissed)
        self.assertTrue(n3.is_dismissed)
        self.assertFalse(other_user_notif.is_dismissed)

    def test_valid_blockchain_auto_dismisses_stale_invalid_alert(self):
        from blockchain.application.blockchain_service import BlockchainApplicationService

        stale = Notification.objects.create(
            recipient=self.superadmin_user,
            title="Data blockchain perlu dicek",
            message="Ditemukan ketidaksesuaian pada rantai data blok. Perlu segera diperiksa.",
            category="blockchain",
            severity="critical",
            dedupe_key="blockchain-invalid-2",
        )
        service = BlockchainApplicationService()
        service.add_block("genesis")
        service.add_block("valid #1")

        admin_client = APIClient()
        admin_client.force_authenticate(user=self.superadmin_user)
        res = admin_client.get("/api/notifications/")
        self.assertEqual(res.status_code, 200)
        stale.refresh_from_db()
        self.assertTrue(stale.is_dismissed)
        self.assertFalse(
            any(item["id"] == stale.id for item in res.data["results"])
        )
