import os
from getpass import getpass
from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand

from admin_module.menu_catalog import (
    deduplicate_active_menus,
    ensure_canonical_menus_and_roles,
)


class Command(BaseCommand):
    help = 'Initialize default system roles, canonical menu catalog, and initial superadmin user'

    def add_arguments(self, parser):
        parser.add_argument(
            '--seed-staff-menus',
            action='store_true',
            help='Opsional: tetapkan menu operasional awal untuk peran admin (staf)',
        )

    def handle(self, *args, **options):
        User = get_user_model()
        Role = apps.get_model('admin_module', 'Role')
        UserRole = apps.get_model('admin_module', 'UserRole')
        Menu = apps.get_model('admin_module', 'Menu')
        RoleMenu = apps.get_model('admin_module', 'RoleMenu')

        merged = deduplicate_active_menus(menu_model=Menu, role_menu_model=RoleMenu)
        counts = ensure_canonical_menus_and_roles(role_model=Role, menu_model=Menu)
        self.stdout.write(
            f"Canonical roles created={counts['created_roles']}, "
            f"menus created={counts['created_menus']}, merged duplicates={merged}"
        )

        superadmin_role = Role.objects.get(name='superadmin')
        admin_role = Role.objects.get(name='admin')

        all_permissions = Permission.objects.all()
        superadmin_role.permissions.set(all_permissions)
        admin_role.permissions.set(all_permissions)

        admin_user, created = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@kkp.go.id',
                'role': 'superadmin',
            },
        )
        if created:
            initial_password = (
                os.environ.get('ADMIN_INITIAL_PASSWORD')
                or getpass('Masukkan kata sandi awal superadmin: ')
            )
            if not initial_password or len(initial_password) < 8:
                raise ValueError('Kata sandi superadmin minimal 8 karakter.')
            admin_user.set_password(initial_password)
            admin_user.is_superuser = True
            admin_user.is_staff = True
            admin_user.save()
            self.stdout.write(f"Created initial superadmin user: {admin_user}")
        else:
            self.stdout.write(f"Initial user already exists: {admin_user}")

        UserRole.objects.get_or_create(user=admin_user, role=superadmin_role)

        if options.get('seed_staff_menus'):
            staff_urls = (
                '/staff',
                '/staff/scales',
                '/admin/catches',
                '/admin/ships',
                '/admin/owners',
                '/admin/captains',
                '/admin/species',
                '/admin/areas',
            )
            for url in staff_urls:
                menu_obj = Menu.objects.filter(url=url, is_active=True).first()
                if menu_obj:
                    RoleMenu.objects.get_or_create(
                        role=admin_role,
                        menu=menu_obj,
                        defaults={
                            'can_view': True,
                            'can_create': True,
                            'can_edit': url != '/staff',
                            'can_delete': url not in ('/staff', '/staff/scales'),
                        },
                    )
            self.stdout.write("Seeded optional operational RoleMenu entries for admin/staff.")

        self.stdout.write(
            getattr(self.style, 'SUCCESS')(
                'Successfully initialized system roles, menus, and superadmin account.'
            )
        )
