from django.db import migrations


def cleanup_cross_portal_role_menus(apps, schema_editor):
    from admin_module.menu_catalog import (
        LEGACY_ROLE_PLACEHOLDER_DESCRIPTIONS,
        SYSTEM_ROLES,
        cleanup_incompatible_role_menus,
    )

    Role = apps.get_model('admin_module', 'Role')
    RoleMenu = apps.get_model('admin_module', 'RoleMenu')

    cleanup_incompatible_role_menus(role_menu_model=RoleMenu)

    for role_data in SYSTEM_ROLES:
        role = Role.objects.filter(name__iexact=role_data['name']).order_by('id').first()
        if role is None:
            continue
        current_desc = (role.description or '').strip()
        if not current_desc or current_desc.lower() in LEGACY_ROLE_PLACEHOLDER_DESCRIPTIONS:
            role.description = role_data['description']
            role.save(update_fields=['description'])


class Migration(migrations.Migration):

    dependencies = [
        ('admin_module', '0003_sync_canonical_menus_and_roles'),
    ]

    operations = [
        migrations.RunPython(cleanup_cross_portal_role_menus, migrations.RunPython.noop),
    ]
