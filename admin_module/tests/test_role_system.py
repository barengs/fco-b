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

    def test_assign_menu_rejects_cross_portal_assignments(self):
        owner_role = self.Role.objects.get(name='owner')
        captain_role = self.Role.objects.get(name='captain')
        regulator_menu = self.Menu.objects.get(url='/regulator')
        owner_fleet_menu = self.Menu.objects.get(url='/owner/fleet')

        self.client.force_authenticate(user=self.superadmin_user)

        owner_reg_res = self.client.post(
            '/api/admin/role-menus/assign_menu/',
            {'role_id': owner_role.id, 'menu_id': regulator_menu.id},
            format='json',
        )
        self.assertEqual(owner_reg_res.status_code, 400)
        self.assertIn('error', owner_reg_res.data)
        self.assertIn('tidak dapat', owner_reg_res.data['error'].lower())
        self.assertFalse(
            self.RoleMenu.objects.filter(role=owner_role, menu=regulator_menu).exists()
        )

        captain_fleet_res = self.client.post(
            '/api/admin/role-menus/assign_menu/',
            {'role_id': captain_role.id, 'menu_id': owner_fleet_menu.id},
            format='json',
        )
        self.assertEqual(captain_fleet_res.status_code, 400)
        self.assertIn('error', captain_fleet_res.data)
        self.assertFalse(
            self.RoleMenu.objects.filter(role=captain_role, menu=owner_fleet_menu).exists()
        )

    def test_assign_menu_allows_compatible_assignments(self):
        owner_role = self.Role.objects.get(name='owner')
        regulator_role = self.Role.objects.get(name='regulator')
        owner_fleet_menu = self.Menu.objects.get(url='/owner/fleet')
        staff_scales_menu = self.Menu.objects.get(url='/staff/scales')

        self.client.force_authenticate(user=self.superadmin_user)

        owner_res = self.client.post(
            '/api/admin/role-menus/assign_menu/',
            {
                'role_id': owner_role.id,
                'menu_id': owner_fleet_menu.id,
                'permissions': {'can_view': True},
            },
            format='json',
        )
        self.assertEqual(owner_res.status_code, 200)
        self.assertTrue(
            self.RoleMenu.objects.filter(role=owner_role, menu=owner_fleet_menu).exists()
        )

        reg_scales_res = self.client.post(
            '/api/admin/role-menus/assign_menu/',
            {
                'role_id': regulator_role.id,
                'menu_id': staff_scales_menu.id,
                'permissions': {'can_view': True},
            },
            format='json',
        )
        self.assertEqual(reg_scales_res.status_code, 200)
        self.assertTrue(
            self.RoleMenu.objects.filter(role=regulator_role, menu=staff_scales_menu).exists()
        )

    def test_patch_and_put_reject_existing_incompatible_role_menu(self):
        owner_role = self.Role.objects.get(name='owner')
        regulator_menu = self.Menu.objects.get(url='/regulator')
        dirty_rm = self.RoleMenu.objects.create(
            role=owner_role,
            menu=regulator_menu,
            can_view=True,
        )

        self.client.force_authenticate(user=self.superadmin_user)

        patch_res = self.client.patch(
            f'/api/admin/role-menus/{dirty_rm.id}/',
            {'can_create': True},
            format='json',
        )
        self.assertEqual(patch_res.status_code, 400)

        put_res = self.client.put(
            f'/api/admin/role-menus/{dirty_rm.id}/',
            {
                'can_view': True,
                'can_create': False,
                'can_edit': False,
                'can_delete': False,
            },
            format='json',
        )
        self.assertEqual(put_res.status_code, 400)

    def test_cleanup_incompatible_role_menus_and_sync_defaults_delete_cross_portal_rows(self):
        from admin_module.menu_catalog import cleanup_incompatible_role_menus

        owner_role = self.Role.objects.get(name='owner')
        captain_role = self.Role.objects.get(name='captain')
        regulator_menu = self.Menu.objects.get(url='/regulator')
        owner_fleet_menu = self.Menu.objects.get(url='/owner/fleet')

        self.RoleMenu.objects.create(role=owner_role, menu=regulator_menu, can_view=True)
        self.RoleMenu.objects.create(role=captain_role, menu=owner_fleet_menu, can_view=True)
        self.RoleMenu.objects.create(role=owner_role, menu=owner_fleet_menu, can_view=True)

        cleaned = cleanup_incompatible_role_menus(role_menu_model=self.RoleMenu)
        self.assertEqual(cleaned, 2)
        self.assertFalse(
            self.RoleMenu.objects.filter(role=owner_role, menu=regulator_menu).exists()
        )
        self.assertFalse(
            self.RoleMenu.objects.filter(role=captain_role, menu=owner_fleet_menu).exists()
        )
        self.assertTrue(
            self.RoleMenu.objects.filter(role=owner_role, menu=owner_fleet_menu).exists()
        )

        # Re-create cross-portal row and verify sync-defaults cleans it up
        self.RoleMenu.objects.create(role=owner_role, menu=regulator_menu, can_view=True)
        self.client.force_authenticate(user=self.superadmin_user)
        sync_res = self.client.post('/api/admin/menus/sync-defaults/', {}, format='json')
        self.assertEqual(sync_res.status_code, 200)
        self.assertGreaterEqual(sync_res.data['cleaned_incompatible_role_menus'], 1)
        self.assertFalse(
            self.RoleMenu.objects.filter(role=owner_role, menu=regulator_menu).exists()
        )
        self.assertTrue(
            self.RoleMenu.objects.filter(role=owner_role, menu=owner_fleet_menu).exists()
        )

    def test_permitted_menus_and_check_configured_permission_exclude_cross_portal_rows(self):
        from admin_module.menu_catalog import (
            check_configured_role_menu_permission,
            get_user_permitted_menus,
        )

        owner_role = self.Role.objects.get(name='owner')
        regulator_menu = self.Menu.objects.get(url='/regulator')
        owner_fleet_menu = self.Menu.objects.get(url='/owner/fleet')

        # Role has ONLY an incompatible RoleMenu row
        self.RoleMenu.objects.create(role=owner_role, menu=regulator_menu, can_view=True)

        permitted = get_user_permitted_menus(self.owner_user)
        self.assertEqual(permitted, [])

        # Must return False (NOT None fallback) when only an incompatible row exists
        self.assertIs(
            check_configured_role_menu_permission(
                self.owner_user, url_paths=['/regulator'], method='GET'
            ),
            False,
        )
        self.assertIs(
            check_configured_role_menu_permission(
                self.owner_user, url_paths=['/owner/fleet'], method='GET'
            ),
            False,
        )

        # When compatible row also exists, only compatible menu is returned
        self.RoleMenu.objects.create(role=owner_role, menu=owner_fleet_menu, can_view=True)
        permitted_with_fleet = get_user_permitted_menus(self.owner_user)
        self.assertEqual([m['url'] for m in permitted_with_fleet], ['/owner/fleet'])

    def test_canonical_role_descriptions_and_migration_0004_replace_legacy_placeholders(self):
        import importlib
        from admin_module.menu_catalog import SYSTEM_ROLES, ensure_canonical_menus_and_roles

        expected_by_name = {r['name']: r['description'] for r in SYSTEM_ROLES}
        owner_role = self.Role.objects.get(name='owner')
        captain_role = self.Role.objects.get(name='captain')

        self.assertEqual(owner_role.description, expected_by_name['owner'])
        self.assertEqual(captain_role.description, expected_by_name['captain'])
        self.assertNotEqual(owner_role.description, 'Pemilik kapal')
        self.assertNotEqual(captain_role.description, 'Nahkoda kapal')

        # ensure_canonical_menus_and_roles updates legacy placeholders
        owner_role.description = 'Pemilik kapal'
        owner_role.save(update_fields=['description'])
        captain_role.description = 'Nahkoda kapal'
        captain_role.save(update_fields=['description'])

        ensure_canonical_menus_and_roles(role_model=self.Role, menu_model=self.Menu)
        owner_role.refresh_from_db()
        captain_role.refresh_from_db()
        self.assertEqual(owner_role.description, expected_by_name['owner'])
        self.assertEqual(captain_role.description, expected_by_name['captain'])

        # Migration 0004 cleans incompatible rows and updates legacy placeholders
        migration_0004 = importlib.import_module(
            'admin_module.migrations.0004_cleanup_cross_portal_role_menus'
        )
        regulator_menu = self.Menu.objects.get(url='/regulator')
        self.RoleMenu.objects.create(role=owner_role, menu=regulator_menu, can_view=True)
        owner_role.description = 'Pemilik kapal'
        owner_role.save(update_fields=['description'])
        captain_role.description = 'Nahkoda kapal'
        captain_role.save(update_fields=['description'])

        migration_0004.cleanup_cross_portal_role_menus(apps, None)
        owner_role.refresh_from_db()
        captain_role.refresh_from_db()
        self.assertFalse(
            self.RoleMenu.objects.filter(role=owner_role, menu=regulator_menu).exists()
        )
        self.assertEqual(owner_role.description, expected_by_name['owner'])
        self.assertEqual(captain_role.description, expected_by_name['captain'])

    def test_post_role_menus_direct_create_returns_400_without_integrity_error(self):
        owner_role = self.Role.objects.get(name='owner')
        regulator_menu = self.Menu.objects.get(url='/regulator')
        initial_count = self.RoleMenu.objects.count()

        self.client.force_authenticate(user=self.superadmin_user)

        empty_res = self.client.post('/api/admin/role-menus/', {}, format='json')
        self.assertEqual(empty_res.status_code, 400)
        self.assertIn('error', empty_res.data)

        direct_res = self.client.post(
            '/api/admin/role-menus/',
            {'role_id': owner_role.id, 'menu_id': regulator_menu.id, 'can_view': True},
            format='json',
        )
        self.assertEqual(direct_res.status_code, 400)
        self.assertIn('error', direct_res.data)
        self.assertEqual(self.RoleMenu.objects.count(), initial_count)
