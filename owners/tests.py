from django.test import TestCase
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from notifications.models import Notification
from owners.models import Captain, CustomUser, Owner
from ships.models import Ship


class OwnerCaptainAccountLifecycleTests(TestCase):
    def setUp(self):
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

        # SuperAdmin creates Captain directly with active login account
        create_res = sa_client.post(
            "/api/owners/captains/",
            {
                "full_name": "Nahkoda Langsung Aktif",
                "license_number": "LIC-SA-02",
                "owner": owner.id,
                "email": "sa_cap@test.com",
                "create_account": True,
                "account_username": "cap_direct",
                "account_password": "Password123!",
                "account_status": "active",
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_res.data["account_status"], "active")
        self.assertEqual(create_res.data["username"], "cap_direct")
        created_id = create_res.data["id"]

        created_user = CustomUser.objects.get(username="cap_direct")
        Token.objects.create(user=created_user)

        # SuperAdmin deactivates -> status becomes Nonaktif and token is revoked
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
