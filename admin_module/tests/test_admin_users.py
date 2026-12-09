from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status
from owners.models import CustomUser
from admin_module.models import AdminProfile, Role


class AdminUserViewSetTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.superadmin_user = CustomUser.objects.create_user(
            username='superadmin',
            email='super@fishpro.id',
            password='testpass123',
            role='superadmin',
            is_superuser=True,
            is_staff=True,
        )
        AdminProfile.objects.create(
            user=self.superadmin_user,
            full_name='Super Admin Utama',
            department='IT Governance',
            position='Super Administrator',
        )

        self.admin_user = CustomUser.objects.create_user(
            username='admin',
            email='staf@fishpro.id',
            password='testpass123',
            role='admin',
            is_staff=True,
        )
        AdminProfile.objects.create(
            user=self.admin_user,
            full_name='Staf Lapangan',
            department='Pelabuhan',
            position='Petugas Dermaga',
        )

        self.regulator_user = CustomUser.objects.create_user(
            username='regulator1',
            email='regulator@fishpro.id',
            password='testpass123',
            role='regulator',
        )
        AdminProfile.objects.create(
            user=self.regulator_user,
            full_name='Pengawas KKP',
            department='KKP',
            position='Regulator Kuota',
        )

        self.regular_user = CustomUser.objects.create_user(
            username='regular',
            password='testpass123',
            role='owner',
        )

    def _extract_results(self, data):
        if isinstance(data, dict) and 'results' in data:
            return data['results']
        return data

    def test_get_admin_users_includes_superadmin_admin_and_regulator(self):
        """Endpoint returns superadmin, admin, and regulator users (excludes owner/captain)."""
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('adminuser-list')
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        rows = self._extract_results(response.data)
        usernames = {row['username'] for row in rows}
        self.assertEqual(usernames, {'superadmin', 'admin', 'regulator1'})

    def test_filter_admin_users_by_role(self):
        """Query param ?role= filters strictly per canonical system role."""
        self.client.force_authenticate(user=self.superadmin_user)
        url = reverse('adminuser-list')

        res_super = self.client.get(url, {'role': 'superadmin'})
        self.assertEqual(res_super.status_code, status.HTTP_200_OK)
        self.assertEqual(
            {r['username'] for r in self._extract_results(res_super.data)},
            {'superadmin'},
        )

        res_admin = self.client.get(url, {'role': 'admin'})
        self.assertEqual(res_admin.status_code, status.HTTP_200_OK)
        self.assertEqual(
            {r['username'] for r in self._extract_results(res_admin.data)},
            {'admin'},
        )

        res_reg = self.client.get(url, {'role': 'regulator'})
        self.assertEqual(res_reg.status_code, status.HTTP_200_OK)
        self.assertEqual(
            {r['username'] for r in self._extract_results(res_reg.data)},
            {'regulator1'},
        )

    def test_search_admin_users_by_profile_and_username(self):
        """Query param ?search= matches username, email, and AdminProfile fields."""
        self.client.force_authenticate(user=self.superadmin_user)
        url = reverse('adminuser-list')
        res = self.client.get(url, {'search': 'Pengawas'})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(
            {r['username'] for r in self._extract_results(res.data)},
            {'regulator1'},
        )

    def test_superadmin_can_register_regulator(self):
        """SuperAdmin can register a regulator and it appears in ?role=regulator."""
        Role.objects.get_or_create(name='regulator')
        self.client.force_authenticate(user=self.superadmin_user)
        url = reverse('adminuser-register-regulator')
        res = self.client.post(
            url,
            {
                'username': 'reg_baru',
                'email': 'reg_baru@fishpro.id',
                'password': 'password123',
                'full_name': 'Regulator Baru',
                'department': 'KKP Pusat',
                'position': 'Auditor Kuota',
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

        list_res = self.client.get(reverse('adminuser-list'), {'role': 'regulator'})
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        self.assertIn(
            'reg_baru',
            {r['username'] for r in self._extract_results(list_res.data)},
        )

    def test_superadmin_can_retrieve_update_and_delete_staff_user(self):
        """SuperAdmin can view detail, update profile/status, and delete staff/regulator accounts."""
        self.client.force_authenticate(user=self.superadmin_user)
        detail_url = reverse('adminuser-detail', args=[self.admin_user.id])

        # Read detail
        get_res = self.client.get(detail_url)
        self.assertEqual(get_res.status_code, status.HTTP_200_OK)
        self.assertEqual(get_res.data['username'], 'admin')

        # Update profile & deactivate
        patch_res = self.client.patch(
            detail_url,
            {
                'full_name': 'Staf Pelabuhan Updated',
                'phone': '08123456789',
                'department': 'Dermaga Utara',
                'is_active': False,
            },
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data['admin_profile']['full_name'], 'Staf Pelabuhan Updated')
        self.assertEqual(patch_res.data['admin_profile']['phone'], '08123456789')
        self.assertFalse(patch_res.data['is_active'])

        # Delete staff account
        del_res = self.client.delete(detail_url)
        self.assertEqual(del_res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(CustomUser.objects.filter(pk=self.admin_user.id).exists())

    def test_superadmin_cannot_delete_or_deactivate_self_and_staff_cannot_mutate(self):
        """Self-delete/deactivation returns 400; non-superadmin PATCH/DELETE returns 403."""
        self.client.force_authenticate(user=self.superadmin_user)
        self_url = reverse('adminuser-detail', args=[self.superadmin_user.id])

        self_deact = self.client.patch(self_url, {'is_active': False}, format='json')
        self.assertEqual(self_deact.status_code, status.HTTP_400_BAD_REQUEST)

        self_del = self.client.delete(self_url)
        self.assertEqual(self_del.status_code, status.HTTP_400_BAD_REQUEST)

        # Regular admin/staff cannot PATCH or DELETE other users
        self.client.force_authenticate(user=self.admin_user)
        reg_url = reverse('adminuser-detail', args=[self.regulator_user.id])
        self.assertEqual(
            self.client.patch(reg_url, {'full_name': 'Blocked'}, format='json').status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(reg_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

