from django.test import TestCase
from rest_framework.test import APIClient

from owners.models import Captain, CustomUser, Owner


class ProfileAndPasswordSelfServiceTests(TestCase):
    def setUp(self):
        self.owner_profile = Owner.objects.create(
            full_name="PT Bahari Mandiri",
            owner_type="company",
            email="owner@bahari.id",
            phone="08123456789",
            address="Jl. Dermaga No. 1",
        )
        self.owner_user = CustomUser.objects.create_user(
            username="owner_bahari",
            email="owner@bahari.id",
            password="OldPassword123!",
            role="owner",
            owner=self.owner_profile,
        )

        self.captain_user = CustomUser.objects.create_user(
            username="kapten_agus",
            email="agus@bahari.id",
            password="OldPassword123!",
            role="captain",
        )
        self.captain_profile = Captain.objects.create(
            full_name="Agus Santoso",
            license_number="SIKPI-889",
            owner=self.owner_profile,
            user=self.captain_user,
            years_of_experience=5,
        )

        self.superadmin_user = CustomUser.objects.create_user(
            username="super_admin",
            email="admin@fishpro.id",
            password="OldPassword123!",
            role="superadmin",
            is_superuser=True,
        )

    def test_owner_can_get_and_update_profile(self):
        client = APIClient()
        client.force_authenticate(user=self.owner_user)

        get_res = client.get("/api/auth/profile/")
        self.assertEqual(get_res.status_code, 200)
        self.assertEqual(get_res.data["profile"]["owner_type"], "company")
        self.assertEqual(get_res.data["profile"]["address"], "Jl. Dermaga No. 1")

        patch_res = client.patch(
            "/api/auth/profile/",
            {
                "full_name": "PT Bahari Nusantara",
                "owner_type": "individual",
                "phone": "0899999999",
                "address": "Pelabuhan Benoa",
                "contact_info": "WhatsApp aktif",
            },
            format="json",
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.data["profile"]["full_name"], "PT Bahari Nusantara")
        self.assertEqual(patch_res.data["profile"]["owner_type"], "individual")
        self.assertEqual(patch_res.data["profile"]["address"], "Pelabuhan Benoa")
        self.assertEqual(patch_res.data["profile"]["contact_info"], "WhatsApp aktif")

    def test_captain_and_superadmin_can_update_role_fields(self):
        cap_client = APIClient()
        cap_client.force_authenticate(user=self.captain_user)
        cap_res = cap_client.patch(
            "/api/auth/profile/",
            {
                "years_of_experience": 9,
                "address": "Muara Baru",
                "phone": "08111222333",
            },
            format="json",
        )
        self.assertEqual(cap_res.status_code, 200)
        self.assertEqual(cap_res.data["profile"]["years_of_experience"], 9)
        self.assertEqual(cap_res.data["profile"]["address"], "Muara Baru")

        adm_client = APIClient()
        adm_client.force_authenticate(user=self.superadmin_user)
        adm_res = adm_client.patch(
            "/api/auth/profile/",
            {
                "full_name": "Makdum Admin",
                "department": "Tata Kelola Data",
                "position": "Koordinator Sistem",
            },
            format="json",
        )
        self.assertEqual(adm_res.status_code, 200)
        self.assertEqual(adm_res.data["profile"]["full_name"], "Makdum Admin")
        self.assertEqual(adm_res.data["profile"]["department"], "Tata Kelola Data")
        self.assertEqual(adm_res.data["profile"]["position"], "Koordinator Sistem")

    def test_change_password_validates_current_and_updates(self):
        client = APIClient()
        client.force_authenticate(user=self.owner_user)

        wrong_res = client.post(
            "/api/auth/change-password/",
            {
                "current_password": "WrongPassword!",
                "new_password": "NewPassword123!",
                "confirm_password": "NewPassword123!",
            },
            format="json",
        )
        self.assertEqual(wrong_res.status_code, 400)

        ok_res = client.post(
            "/api/auth/change-password/",
            {
                "current_password": "OldPassword123!",
                "new_password": "NewPassword123!",
                "confirm_password": "NewPassword123!",
            },
            format="json",
        )
        self.assertEqual(ok_res.status_code, 200)
        self.owner_user.refresh_from_db()
        self.assertTrue(self.owner_user.check_password("NewPassword123!"))

    def test_auto_lock_minutes_persisted_in_profile_and_login(self):
        client = APIClient()
        client.force_authenticate(user=self.superadmin_user)

        get_res = client.get("/api/auth/profile/")
        self.assertEqual(get_res.status_code, 200)
        self.assertEqual(get_res.data["auto_lock_minutes"], 0)
        self.assertEqual(get_res.data["profile"]["auto_lock_minutes"], 0)

        bad_res = client.patch(
            "/api/auth/profile/",
            {"auto_lock_minutes": 2000},
            format="json",
        )
        self.assertEqual(bad_res.status_code, 400)

        patch_res = client.patch(
            "/api/auth/profile/",
            {"auto_lock_minutes": 15},
            format="json",
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.data["auto_lock_minutes"], 15)
        self.assertEqual(patch_res.data["profile"]["auto_lock_minutes"], 15)

        self.superadmin_user.refresh_from_db()
        self.assertEqual(self.superadmin_user.auto_lock_minutes, 15)

        anon_client = APIClient()
        login_res = anon_client.post(
            "/api/auth/login/",
            {"username": "super_admin", "password": "OldPassword123!"},
            format="json",
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertEqual(login_res.data["auto_lock_minutes"], 15)
        self.assertEqual(login_res.data["profile"]["auto_lock_minutes"], 15)

    def test_password_reset_request_dispatches_otp_email(self):
        import re
        from django.core import mail
        from rest_framework.test import APIClient

        if not self.owner_user.email:
            self.owner_user.email = "owner_reset@fishpro.id"
            self.owner_user.save(update_fields=["email"])

        mail.outbox.clear()
        anon_client = APIClient()
        res = anon_client.post(
            "/api/auth/reset-password/request/",
            {"identifier": self.owner_user.email},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(self.owner_user.email, mail.outbox[0].to)
        self.assertRegex(mail.outbox[0].body, r"\b\d{6}\b")
