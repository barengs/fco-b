from django.test import TestCase
from django.contrib.auth import get_user_model
from django.apps import apps
from owners.models import CustomUser

class RoleSystemTestCase(TestCase):
    def setUp(self):
        """Set up test data"""
        self.User = get_user_model()
        
        # Get models using apps.get_model
        self.Role = apps.get_model('admin_module', 'Role')
        self.UserRole = apps.get_model('admin_module', 'UserRole')
        
        # Create test roles
        self.admin_role = self.Role.objects.create(name='admin', description='Administrator')
        self.owner_role = self.Role.objects.create(name='owner', description='Owner')
        self.captain_role = self.Role.objects.create(name='captain', description='Captain')
        
        # Create test users
        self.admin_user = self.User.objects.create_user(
            username='testadmin',
            email='admin@test.com',
            password='testpass123',
            role='admin'
        )
        
        self.owner_user = self.User.objects.create_user(
            username='testowner',
            email='owner@test.com',
            password='testpass123',
            role='owner'
        )
        
        self.captain_user = self.User.objects.create_user(
            username='testcaptain',
            email='captain@test.com',
            password='testpass123',
            role='captain'
        )

    def test_role_assignment_via_flexible_system(self):
        """Test that users can be assigned roles via the flexible system"""
        # Assign roles using the flexible system
        self.UserRole.objects.create(user=self.admin_user, role=self.admin_role)
        self.UserRole.objects.create(user=self.owner_user, role=self.owner_role)
        self.UserRole.objects.create(user=self.captain_user, role=self.captain_role)
        
        # Check that roles are assigned correctly
        self.assertTrue(self.UserRole.objects.filter(user=self.admin_user, role=self.admin_role).exists())
        self.assertTrue(self.UserRole.objects.filter(user=self.owner_user, role=self.owner_role).exists())
        self.assertTrue(self.UserRole.objects.filter(user=self.captain_user, role=self.captain_role).exists())

    def test_user_role_determination(self):
        """Test that user roles are determined correctly"""
        # Assign roles using the flexible system
        self.UserRole.objects.create(user=self.admin_user, role=self.admin_role)
        self.UserRole.objects.create(user=self.owner_user, role=self.owner_role)
        self.UserRole.objects.create(user=self.captain_user, role=self.captain_role)
        
        # Test admin user
        admin_roles = [user_role.role.name for user_role in self.admin_user.userrole_set.all()]
        self.assertIn('admin', admin_roles)
        
        # Test owner user
        owner_roles = [user_role.role.name for user_role in self.owner_user.userrole_set.all()]
        self.assertIn('owner', owner_roles)
        
        # Test captain user
        captain_roles = [user_role.role.name for user_role in self.captain_user.userrole_set.all()]
        self.assertIn('captain', captain_roles)

    def test_backward_compatibility(self):
        """Test that the old role system still works as fallback"""
        # Users without flexible roles should still be identified by their role field
        user_roles = [user_role.role.name for user_role in self.admin_user.userrole_set.all()]
        # Since we haven't assigned flexible roles yet, it should fall back to the role field
        self.assertEqual(self.admin_user.role, 'admin')
        self.assertEqual(self.owner_user.role, 'owner')
        self.assertEqual(self.captain_user.role, 'captain')


class StrictRbacMenuSystemTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        from rest_framework.test import APIClient
        from admin_module.menu_catalog import ensure_canonical_menus_and_roles

        cache.clear()
        self.client = APIClient()
        self.User = get_user_model()
        self.Role = apps.get_model('admin_module', 'Role')
        self.Menu = apps.get_model('admin_module', 'Menu')
        self.RoleMenu = apps.get_model('admin_module', 'RoleMenu')
        ensure_canonical_menus_and_roles(role_model=self.Role, menu_model=self.Menu)

        self.superadmin_user = self.User.objects.create_user(
            username='sa_rbac',
            email='sa@rbac.test',
            password='Password123!',
            role='superadmin',
            is_superuser=True,
            is_staff=True,
        )
        self.staff_user = self.User.objects.create_user(
            username='staff_rbac',
            email='staff@rbac.test',
            password='Password123!',
            role='admin',
            is_staff=True,
        )
        self.owner_user = self.User.objects.create_user(
            username='owner_rbac',
            email='owner@rbac.test',
            password='Password123!',
            role='owner',
        )
        self.captain_user = self.User.objects.create_user(
            username='captain_rbac',
            email='captain@rbac.test',
            password='Password123!',
            role='captain',
        )
        self.regulator_user = self.User.objects.create_user(
            username='regulator_rbac',
            email='regulator@rbac.test',
            password='Password123!',
            role='regulator',
        )

    def tearDown(self):
        from django.core.cache import cache

        cache.clear()

    def test_superadmin_has_full_menus_while_unassigned_roles_return_empty(self):
        # Migration 0003 populates Role and Menu catalog without pre-assigning RoleMenu rows.
        self.assertEqual(self.RoleMenu.objects.count(), 0)
        self.assertGreaterEqual(self.Menu.objects.filter(is_active=True).count(), 20)

        sa_login = self.client.post(
            '/api/auth/login/',
            {'username': 'sa_rbac', 'password': 'Password123!'},
            format='json',
        )
        self.assertEqual(sa_login.status_code, 200)
        self.assertEqual(sa_login.data['user_as'], 'superadmin')
        self.assertGreaterEqual(len(sa_login.data['menus']), 20)
        self.assertTrue(all(m['can_view'] and m['can_delete'] for m in sa_login.data['menus']))

        for uname in ('staff_rbac', 'owner_rbac', 'captain_rbac', 'regulator_rbac'):
            res = self.client.post(
                '/api/auth/login/',
                {'username': uname, 'password': 'Password123!'},
                format='json',
            )
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.data['menus'], [], f"{uname} should start with 0 menus")

    def test_only_superadmin_can_manage_roles_menus_and_assignments(self):
        self.client.force_authenticate(user=self.staff_user)
        for endpoint in ('/api/admin/roles/', '/api/admin/menus/', '/api/admin/role-menus/'):
            self.assertEqual(self.client.get(endpoint).status_code, 403)

        fleet_menu = self.Menu.objects.get(url='/owner/fleet')
        owner_role = self.Role.objects.get(name='owner')
        assign_res = self.client.post(
            '/api/admin/role-menus/assign_menu/',
            {'role_id': owner_role.id, 'menu_id': fleet_menu.id},
            format='json',
        )
        self.assertEqual(assign_res.status_code, 403)

    def test_superadmin_assigns_owner_and_captain_menus_and_enforces_api_crud(self):
        owner_role = self.Role.objects.get(name='owner')
        captain_role = self.Role.objects.get(name='captain')
        fleet_menu = self.Menu.objects.get(url='/owner/fleet')
        ship_menu = self.Menu.objects.get(url='/captain/ship')

        self.client.force_authenticate(user=self.superadmin_user)
        self.assertEqual(
            self.client.post(
                '/api/admin/role-menus/assign_menu/',
                {
                    'role_id': owner_role.id,
                    'menu_id': fleet_menu.id,
                    'permissions': {
                        'can_view': True,
                        'can_create': False,
                        'can_edit': False,
                        'can_delete': False,
                    },
                },
                format='json',
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                '/api/admin/role-menus/assign_menu/',
                {
                    'role_id': captain_role.id,
                    'menu_id': ship_menu.id,
                    'permissions': {'can_view': True, 'can_create': False},
                },
                format='json',
            ).status_code,
            200,
        )

        # Profile endpoint stays synced with newly assigned menus
        self.client.force_authenticate(user=self.owner_user)
        owner_profile = self.client.get('/api/auth/profile/')
        self.assertEqual(owner_profile.status_code, 200)
        self.assertEqual([m['url'] for m in owner_profile.data['menus']], ['/owner/fleet'])
        self.assertFalse(owner_profile.data['menus'][0]['can_create'])

        # Configured RoleMenu blocks disallowed write operations on API endpoints
        Owner = apps.get_model('owners', 'Owner')
        owner_profile = Owner.objects.create(full_name='Pemilik Uji', owner_type='individual')
        self.owner_user.owner = owner_profile
        self.owner_user.save(update_fields=['owner'])
        create_ship = self.client.post(
            '/api/ships/ships/',
            {'name': 'KM Blokir', 'registration_number': 'REG-BLK-01'},
            format='json',
        )
        self.assertEqual(create_ship.status_code, 403)

        self.client.force_authenticate(user=self.captain_user)
        captain_profile = self.client.get('/api/auth/profile/')
        self.assertEqual([m['url'] for m in captain_profile.data['menus']], ['/captain/ship'])

    def test_duplicate_menu_url_rejected_and_sync_defaults_merges_dupes(self):
        self.client.force_authenticate(user=self.superadmin_user)
        dup_res = self.client.post(
            '/api/admin/menus/',
            {'name': 'Duplikat Kapal', 'url': '/admin/ships/'},
            format='json',
        )
        self.assertEqual(dup_res.status_code, 400)

        # Simulate legacy duplicate Menu row inserted directly in DB
        self.Menu.objects.create(name='Kapal Duplikat', url='/admin/ships', is_active=True)
        sync_res = self.client.post('/api/admin/menus/sync-defaults/', {}, format='json')
        self.assertEqual(sync_res.status_code, 200)
        self.assertEqual(sync_res.data['merged_duplicates'], 1)
        self.assertEqual(self.Menu.objects.filter(url='/admin/ships', is_active=True).count(), 1)

    def test_dashboard_endpoints_enforce_role_menu_permissions(self):
        """Dashboard APIs reject non-superadmin users when their RoleMenu excludes the dashboard URL."""
        regulator_role = self.Role.objects.get(name='regulator')
        audit_menu = self.Menu.objects.get(url='/regulator/audit')
        beranda_reg = self.Menu.objects.get(url='/regulator')

        # Regulator only has Audit Kuota (NOT Beranda Regulator) -> /api/dashboard/regulator/ returns 403
        self.RoleMenu.objects.create(
            role=regulator_role,
            menu=audit_menu,
            can_view=True,
        )
        self.client.force_authenticate(user=self.regulator_user)
        denied_res = self.client.get('/api/dashboard/regulator/')
        self.assertEqual(denied_res.status_code, 403)

        # Grant Beranda Regulator -> /api/dashboard/regulator/ returns 200
        self.RoleMenu.objects.create(
            role=regulator_role,
            menu=beranda_reg,
            can_view=True,
        )
        allowed_res = self.client.get('/api/dashboard/regulator/')
        self.assertEqual(allowed_res.status_code, 200)

        # Super Admin always bypasses RoleMenu restrictions on all dashboard endpoints
        self.client.force_authenticate(user=self.superadmin_user)
        super_res = self.client.get('/api/dashboard/regulator/')
        self.assertEqual(super_res.status_code, 200)
