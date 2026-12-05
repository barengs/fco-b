from django.core.cache import cache
from django.test import TestCase
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from notifications.models import Notification
from owners.models import Captain, CustomUser, Owner
from ships.models import Ship


class OwnerCaptainAccountLifecycleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.superadmin = CustomUser.objects.create_user(
            username="superadmin_u",
            email="super@fishpro.id",
            password="Password123!",
            role="superadmin",
            is_superuser=True,
        )
        self.staff = CustomUser.objects.create_user(
            username="staff_u",
            email="staff@fishpro.id",
            password="Password123!",
            role="admin",
            is_staff=True,
        )

    def tearDown(self):
        cache.clear()

    def test_owner_unlinked_register_pending_then_superadmin_activates(self):
        # 1. Admin creates Owner without login account -> Nonaktif
        owner = Owner.objects.create(
            full_name="PT Laut Biru",
            owner_type="company",
            email="lautbiru@test.com",
            phone="0811112222",
        )
        Ship.objects.create(
            name="KM Biru 01",
            registration_number="REG-BIRU-01",
            owner=owner,
            gross_tonnage=40.0,
        )

        sa_client = APIClient()
        sa_client.force_authenticate(user=self.superadmin)
        list_res = sa_client.get("/api/owners/owners/")
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        rows = list_res.data if isinstance(list_res.data, list) else list_res.data["results"]
        self.assertEqual(rows[0]["account_status"], "inactive")
        self.assertEqual(rows[0]["account_status_label"], "Nonaktif")
        self.assertFalse(rows[0]["has_account"])

        # 2. Owner self-registers -> Diproses
        anon = APIClient()
        with self.captureOnCommitCallbacks(execute=True):
            reg_res = anon.post(
                "/api/auth/register/",
                {
                    "username": "pt_lautbiru",
                    "email": "lautbiru@test.com",
                    "password": "Password123!",
                    "password_confirm": "Password123!",
                    "role": "owner",
                    "full_name": "PT Laut Biru",
                    "ship_code": "REG-BIRU-01",
                },
                format="json",
            )
        self.assertEqual(reg_res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(reg_res.data["pending_verification"])
        self.assertFalse(reg_res.data["is_active"])

        owner_detail = sa_client.get(f"/api/owners/owners/{owner.id}/")
        self.assertEqual(owner_detail.data["account_status"], "pending")
        self.assertEqual(owner_detail.data["account_status_label"], "Diproses")
        self.assertEqual(owner_detail.data["username"], "pt_lautbiru")
        self.assertTrue(owner_detail.data["has_account"])

        notif = Notification.objects.filter(recipient=self.superadmin, category="account").first()
        self.assertIsNotNone(notif)
        self.assertEqual(notif.action_url, "/admin/owners")

        # 3. SuperAdmin activates account -> Aktif & login succeeds
        act_res = sa_client.post(
            f"/api/owners/owners/{owner.id}/account-status/",
            {"is_active": True},
            format="json",
        )
        self.assertEqual(act_res.status_code, status.HTTP_200_OK)
        self.assertEqual(act_res.data["account_status"], "active")
        self.assertEqual(act_res.data["account_status_label"], "Aktif")
        self.assertTrue(act_res.data["is_active"])

        login_res = anon.post(
            "/api/auth/login/",
            {"username": "pt_lautbiru", "password": "Password123!"},
            format="json",
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        self.assertIn("token", login_res.data)

    def test_captain_license_register_pending_then_superadmin_creates_and_toggles(self):
        owner = Owner.objects.create(full_name="Owner Jaya", owner_type="individual")
        captain_pending = Captain.objects.create(
            full_name="Nahkoda Pending",
            license_number="LIC-PEND-01",
            owner=owner,
        )

        anon = APIClient()
        with self.captureOnCommitCallbacks(execute=True):
            reg_res = anon.post(
                "/api/auth/register/",
                {
                    "username": "cap_pending",
                    "email": "cap_pending@test.com",
                    "password": "Password123!",
                    "password_confirm": "Password123!",
                    "role": "captain",
                    "full_name": "Nahkoda Pending",
                    "license_number": "LIC-PEND-01",
                },
                format="json",
            )
        self.assertEqual(reg_res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(reg_res.data["pending_verification"])

        sa_client = APIClient()
        sa_client.force_authenticate(user=self.superadmin)
        pend_filter = sa_client.get("/api/owners/captains/?account_status=pending")
        rows = pend_filter.data if isinstance(pend_filter.data, list) else pend_filter.data["results"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], captain_pending.id)
        self.assertEqual(rows[0]["account_status_label"], "Diproses")

        notif = Notification.objects.filter(recipient=self.superadmin, category="account").first()
        self.assertIsNotNone(notif)
        self.assertEqual(notif.action_url, "/admin/captains")

        # SuperAdmin can optionally create Captain login account directly if desired (requires email)
        sa_create_no_email = sa_client.post(
            "/api/owners/captains/",
            {
                "full_name": "Nahkoda Tanpa Email",
                "license_number": "LIC-NO-MAIL",
                "owner": owner.id,
                "create_account": True,
                "account_username": "cap_no_mail",
                "account_password": "Password123!",
                "account_status": "active",
            },
            format="json",
        )
        self.assertEqual(sa_create_no_email.status_code, status.HTTP_400_BAD_REQUEST)

        sa_create_direct = sa_client.post(
            "/api/owners/captains/",
            {
                "full_name": "Nahkoda Dibuat Admin",
                "license_number": "LIC-SA-DIRECT",
                "owner": owner.id,
                "email": "sa_cap_direct@test.com",
                "create_account": True,
                "account_username": "cap_direct",
                "account_password": "Password123!",
                "account_status": "active",
            },
            format="json",
        )
        self.assertEqual(sa_create_direct.status_code, status.HTTP_201_CREATED)
        self.assertEqual(sa_create_direct.data["username"], "cap_direct")
        self.assertEqual(sa_create_direct.data["account_status"], "active")

        # Or Captain registers via /register linking a ship registration number -> Diproses
        ship_for_cap = Ship.objects.create(
            name="KM Cakalang 02",
            registration_number="REG-CAP-02",
            owner=owner,
            gross_tonnage=30.0,
        )
        with self.captureOnCommitCallbacks(execute=True):
            cap_reg_res = anon.post(
                "/api/auth/register/",
                {
                    "username": "cap_ship_reg",
                    "email": "cap_ship@test.com",
                    "password": "Password123!",
                    "password_confirm": "Password123!",
                    "role": "captain",
                    "full_name": "Nahkoda Taut Kapal",
                    "license_number": "LIC-SA-02",
                    "ship_code": ship_for_cap.registration_number,
                },
                format="json",
            )
        self.assertEqual(cap_reg_res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(cap_reg_res.data["pending_verification"])
        self.assertFalse(cap_reg_res.data["is_active"])

        created_user = CustomUser.objects.get(username="cap_ship_reg")
        created_id = created_user.captain.id

        # SuperAdmin confirms Diproses -> Aktif, then can deactivate & revoke tokens
        act_cap_res = sa_client.post(
            f"/api/owners/captains/{created_id}/account-status/",
            {"is_active": True},
            format="json",
        )
        self.assertEqual(act_cap_res.status_code, status.HTTP_200_OK)
        self.assertEqual(act_cap_res.data["account_status"], "active")
        Token.objects.create(user=created_user)

        deact_res = sa_client.post(
            f"/api/owners/captains/{created_id}/account-status/",
            {"is_active": False},
            format="json",
        )
        self.assertEqual(deact_res.status_code, status.HTTP_200_OK)
        self.assertEqual(deact_res.data["account_status"], "inactive")
        self.assertEqual(deact_res.data["account_status_label"], "Nonaktif")
        self.assertEqual(Token.objects.filter(user=created_user).count(), 0)

    def test_non_superadmin_cannot_create_account_or_toggle_status(self):
        owner = Owner.objects.create(full_name="Owner Restricted", owner_type="individual")

        staff_client = APIClient()
        staff_client.force_authenticate(user=self.staff)

        forbid_create = staff_client.post(
            "/api/owners/owners/",
            {
                "full_name": "Owner Bypass",
                "owner_type": "individual",
                "create_account": True,
                "account_username": "bypass_u",
                "account_password": "Password123!",
            },
            format="json",
        )
        self.assertEqual(forbid_create.status_code, status.HTTP_403_FORBIDDEN)

        forbid_toggle = staff_client.post(
            f"/api/owners/owners/{owner.id}/account-status/",
            {"is_active": True},
            format="json",
        )
        self.assertEqual(forbid_toggle.status_code, status.HTTP_403_FORBIDDEN)

    def test_superadmin_can_confirm_and_sync_email_only_after_self_registration(self):
        sa_client = APIClient()
        sa_client.force_authenticate(user=self.superadmin)

        created_res = sa_client.post(
            "/api/owners/owners/",
            {
                "full_name": "Pemilik Profil Awal",
                "owner_type": "individual",
                "email": "awal@samudera.id",
            },
            format="json",
        )
        self.assertEqual(created_res.status_code, status.HTTP_201_CREATED)
        owner_id = created_res.data["id"]
        self.assertFalse(created_res.data["has_account"])
        self.assertIsNone(created_res.data["username"])
        self.assertEqual(created_res.data["account_status"], "inactive")

        # Cannot activate before user self-registers
        cannot_activate = sa_client.patch(
            f"/api/owners/owners/{owner_id}/",
            {"account_status": "active"},
            format="json",
        )
        self.assertEqual(cannot_activate.status_code, status.HTTP_400_BAD_REQUEST)

        # Pre-register ship by SuperAdmin; unregistered ship_code must be rejected
        anon = APIClient()
        check_missing = anon.get("/api/ships/check-ship/?registration_number=REG-TIDAK-ADA&role=owner")
        self.assertEqual(check_missing.status_code, status.HTTP_200_OK)
        self.assertFalse(check_missing.data["exists"])
        self.assertEqual(check_missing.data["status"], "not_found")

        reg_missing_ship = anon.post(
            "/api/auth/register/",
            {
                "username": "user_kapal_palsu",
                "email": "palsu@samudera.id",
                "password": "Password123!",
                "password_confirm": "Password123!",
                "role": "owner",
                "full_name": "Pemilik Kapal Palsu",
                "ship_code": "REG-TIDAK-ADA",
            },
            format="json",
        )
        self.assertEqual(reg_missing_ship.status_code, status.HTTP_400_BAD_REQUEST)

        Ship.objects.create(
            name="KM Baru 01",
            registration_number="REG-NEW-01",
            owner_id=owner_id,
            gross_tonnage=25.0,
        )

        # User self-registers with registered ship -> Diproses
        with self.captureOnCommitCallbacks(execute=True):
            anon.post(
                "/api/auth/register/",
                {
                    "username": "user_daftar_sendiri",
                    "email": "awal@samudera.id",
                    "password": "Password123!",
                    "password_confirm": "Password123!",
                    "role": "owner",
                    "full_name": "Pemilik Profil Awal",
                    "ship_code": "REG-NEW-01",
                },
                format="json",
            )

        linked_user = CustomUser.objects.get(username="user_daftar_sendiri")
        self.assertFalse(linked_user.is_active)
        self.assertTrue(linked_user.is_pending_verification)

        # SuperAdmin confirms & updates email; username cannot be overwritten manually
        update_res = sa_client.patch(
            f"/api/owners/owners/{owner_id}/",
            {
                "account_status": "active",
                "account_email": "baru@samudera.id",
            },
            format="json",
        )
        self.assertEqual(update_res.status_code, status.HTTP_200_OK)
        linked_user.refresh_from_db()
        self.assertTrue(linked_user.is_active)
        self.assertFalse(linked_user.is_pending_verification)
        self.assertEqual(linked_user.email, "baru@samudera.id")
        self.assertEqual(linked_user.username, "user_daftar_sendiri")
        self.assertEqual(update_res.data["email"], "baru@samudera.id")
        self.assertEqual(update_res.data["account_status"], "active")

    def test_login_returns_distinct_pending_and_inactive_validation(self):
        """Login returns distinct 403 codes/messages for pending vs deactivated owner/captain accounts."""
        sa_client = APIClient()
        sa_client.force_authenticate(user=self.superadmin)
        anon = APIClient()

        owner = Owner.objects.create(
            full_name="Pemilik Status",
            owner_type="individual",
            email="pemilik_status@test.com",
        )
        captain = Captain.objects.create(
            full_name="Nahkoda Status",
            license_number="LIC-STATUS-01",
            owner=owner,
            email="nahkoda_status@test.com",
        )
        Ship.objects.create(
            name="KM Status 01",
            registration_number="REG-STAT-01",
            owner=owner,
            captain=captain,
            gross_tonnage=30.0,
        )

        # Self-register both owner and captain linked to the ship -> pending_verification=True
        anon.post(
            "/api/auth/register/",
            {
                "username": "owner_pending_login",
                "email": "pemilik_status@test.com",
                "password": "OwnerPass123!",
                "password_confirm": "OwnerPass123!",
                "role": "owner",
                "full_name": "Pemilik Status",
                "ship_code": "REG-STAT-01",
            },
            format="json",
        )
        anon.post(
            "/api/auth/register/",
            {
                "username": "captain_pending_login",
                "email": "nahkoda_status@test.com",
                "password": "CaptainPass123!",
                "password_confirm": "CaptainPass123!",
                "role": "captain",
                "full_name": "Nahkoda Status",
                "ship_code": "REG-STAT-01",
                "license_number": "LIC-STATUS-01",
            },
            format="json",
        )

        # 1. Wrong password must still return 400 (must not leak status)
        wrong_pwd = anon.post(
            "/api/auth/login/",
            {"username": "owner_pending_login", "password": "WrongPassword!"},
            format="json",
        )
        self.assertEqual(wrong_pwd.status_code, status.HTTP_400_BAD_REQUEST)

        # 2. Pending owner login (username & ship_code) -> 403 account_pending
        for ident in ("owner_pending_login", "REG-STAT-01"):
            res = anon.post(
                "/api/auth/login/",
                {"username": ident, "password": "OwnerPass123!"},
                format="json",
            )
            self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
            self.assertEqual(res.data["error_code"], "account_pending")
            self.assertEqual(res.data["account_status"], "pending")

        # 3. Pending captain login (username & shared ship_code) -> 403 account_pending
        for ident in ("captain_pending_login", "REG-STAT-01"):
            res = anon.post(
                "/api/auth/login/",
                {"username": ident, "password": "CaptainPass123!"},
                format="json",
            )
            self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
            self.assertEqual(res.data["error_code"], "account_pending")
            self.assertEqual(res.data["account_status"], "pending")

        # Activate both, then verify captain can login with shared ship registration number
        cache.clear()
        self.assertEqual(
            sa_client.post(
                f"/api/owners/owners/{owner.id}/account-status/",
                {"is_active": True},
                format="json",
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            sa_client.post(
                f"/api/owners/captains/{captain.id}/account-status/",
                {"is_active": True},
                format="json",
            ).status_code,
            status.HTTP_200_OK,
        )
        cap_active_login = anon.post(
            "/api/auth/login/",
            {"username": "REG-STAT-01", "password": "CaptainPass123!"},
            format="json",
        )
        self.assertEqual(cap_active_login.status_code, status.HTTP_200_OK)
        self.assertEqual(cap_active_login.data["username"], "captain_pending_login")

        # 4. Admin deactivates both -> 403 account_inactive
        sa_client.post(
            f"/api/owners/owners/{owner.id}/account-status/",
            {"is_active": False, "reason": "Dokumen kedaluwarsa"},
            format="json",
        )
        sa_client.post(
            f"/api/owners/captains/{captain.id}/account-status/",
            {"is_active": False, "reason": "Sertifikat habis masa berlaku"},
            format="json",
        )

        owner_inactive = anon.post(
            "/api/auth/login/",
            {"username": "owner_pending_login", "password": "OwnerPass123!"},
            format="json",
        )
        self.assertEqual(owner_inactive.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(owner_inactive.data["error_code"], "account_inactive")
        self.assertEqual(owner_inactive.data["account_status"], "inactive")

        captain_inactive = anon.post(
            "/api/auth/login/",
            {"username": "REG-STAT-01", "password": "CaptainPass123!"},
            format="json",
        )
        self.assertEqual(captain_inactive.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(captain_inactive.data["error_code"], "account_inactive")
        self.assertEqual(captain_inactive.data["account_status"], "inactive")
