from django.db import migrations


def seed_canonical_menus(apps, schema_editor):
    from admin_module.menu_catalog import ensure_canonical_menus

    Menu = apps.get_model('admin_module', 'Menu')
    ensure_canonical_menus(menu_model=Menu)


class Migration(migrations.Migration):

    dependencies = [
        ('admin_module', '0002_initial'),
    ]

    operations = [
        migrations.RunPython(seed_canonical_menus, migrations.RunPython.noop),
    ]
