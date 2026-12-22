from django.db import migrations, models


OWNER_SVG = (
    '<svg viewBox="-58 -58 116 116" xmlns="http://www.w3.org/2000/svg">'
    '<defs><clipPath id="clip"><circle r="56"/></clipPath></defs>'
    '<circle r="56" fill="#FAC775"/>'
    '<g clip-path="url(#clip)">'
    '<rect x="-6" y="8" width="12" height="14" fill="#C68642"/>'
    '<path d="M-44 60 Q-42 20 0 20 Q42 20 44 60Z" fill="#085041"/>'
    '<path d="M-10 20 L0 38 L10 20Z" fill="#FAEEDA"/>'
    '<path d="M-10 20 L-24 23 L-12 46 L-2 30Z" fill="#04342C"/>'
    '<path d="M10 20 L24 23 L12 46 L2 30Z" fill="#04342C"/>'
    '<path d="M-22 32 L-22 43 L-15 43Z" fill="#FFFFFF"/>'
    '<path d="M-25 45 L-14 45 L-16 48 L-23 48Z" fill="#EF9F27"/>'
    '<circle cx="-19" cy="-5" r="4" fill="#C68642"/>'
    '<circle cx="19" cy="-5" r="4" fill="#C68642"/>'
    '<circle cx="0" cy="-6" r="19" fill="#C68642"/>'
    '<path d="M-8 -10 L-3 -11 M3 -11 L8 -10" stroke="#888780" stroke-width="1.6" stroke-linecap="round"/>'
    '<circle cx="-7" cy="-5" r="2" fill="#2C2C2A"/>'
    '<circle cx="7" cy="-5" r="2" fill="#2C2C2A"/>'
    '<path d="M-9 3 Q-4 0 0 3 Q4 0 9 3 Q4 7 0 5 Q-4 7 -9 3Z" fill="#5F5E5A"/>'
    '<path d="M-4 9 Q0 12 4 9" stroke="#5a3318" stroke-width="1.8" fill="none" stroke-linecap="round"/>'
    '<path d="M-17 -18 Q-17 -38 0 -38 Q17 -38 17 -18Z" fill="#F5E6C4"/>'
    '<rect x="-17" y="-25" width="34" height="6" fill="#085041"/>'
    '<ellipse cx="0" cy="-16" rx="30" ry="7" fill="#F5E6C4" stroke="#BA7517" stroke-width="0.8"/>'
    '</g></svg>'
)

CAPTAIN_SVG = (
    '<svg viewBox="-58 -58 116 116" xmlns="http://www.w3.org/2000/svg">'
    '<defs><clipPath id="clip"><circle r="56"/></clipPath></defs>'
    '<circle r="56" fill="#378ADD"/>'
    '<g clip-path="url(#clip)">'
    '<rect x="-6" y="8" width="12" height="14" fill="#D9A066"/>'
    '<path d="M-44 60 Q-42 20 0 20 Q42 20 44 60Z" fill="#FFFFFF"/>'
    '<g transform="rotate(-24 -33 30)">'
    '<rect x="-41" y="27" width="16" height="7" rx="1" fill="#042C53"/>'
    '<path d="M-39 28 V33 M-35 28 V33 M-31 28 V33" stroke="#EF9F27" stroke-width="1.5"/>'
    '</g>'
    '<g transform="rotate(24 33 30)">'
    '<rect x="25" y="27" width="16" height="7" rx="1" fill="#042C53"/>'
    '<path d="M27 28 V33 M31 28 V33 M35 28 V33" stroke="#EF9F27" stroke-width="1.5"/>'
    '</g>'
    '<path d="M-10 20 L0 32 L10 20Z" fill="#D9A066"/>'
    '<path d="M-3 28 L3 28 L4 46 L0 50 L-4 46Z" fill="#042C53"/>'
    '<circle cx="-12" cy="42" r="2" fill="#EF9F27"/>'
    '<circle cx="-12" cy="53" r="2" fill="#EF9F27"/>'
    '<circle cx="12" cy="42" r="2" fill="#EF9F27"/>'
    '<circle cx="12" cy="53" r="2" fill="#EF9F27"/>'
    '<circle cx="-19" cy="-5" r="4" fill="#D9A066"/>'
    '<circle cx="19" cy="-5" r="4" fill="#D9A066"/>'
    '<circle cx="0" cy="-6" r="19" fill="#D9A066"/>'
    '<path d="M-17 0 Q-17 22 0 25 Q17 22 17 0 Q10 9 0 9 Q-10 9 -17 0Z" fill="#F1EFE8" stroke="#B4B2A9" stroke-width="0.8"/>'
    '<path d="M-8 -10 L-3 -11 M3 -11 L8 -10" stroke="#B4B2A9" stroke-width="1.6" stroke-linecap="round"/>'
    '<circle cx="-7" cy="-5" r="2" fill="#2C2C2A"/>'
    '<circle cx="7" cy="-5" r="2" fill="#2C2C2A"/>'
    '<path d="M-6 4 Q0 1 6 4 Q0 7 -6 4Z" fill="#FFFFFF" stroke="#B4B2A9" stroke-width="0.6"/>'
    '<path d="M-20 -20 Q-20 -37 0 -37 Q20 -37 20 -20Z" fill="#FFFFFF" stroke="#D3D1C7"/>'
    '<rect x="-21" y="-23" width="42" height="8" rx="2" fill="#042C53"/>'
    '<circle cx="0" cy="-19" r="4.5" fill="#EF9F27"/>'
    '<path d="M0 -22 V-16 M-2.5 -17.5 Q0 -14.5 2.5 -17.5" stroke="#042C53" stroke-width="1" fill="none"/>'
    '</g></svg>'
)

ADMIN_SVG = (
    '<svg viewBox="-58 -58 116 116" xmlns="http://www.w3.org/2000/svg">'
    '<defs><clipPath id="clip"><circle r="56"/></clipPath></defs>'
    '<circle r="56" fill="#9FE1CB"/>'
    '<g clip-path="url(#clip)">'
    '<path d="M-23 -8 Q-24 -32 0 -32 Q24 -32 23 -8 L24 26 Q0 32 -24 26Z" fill="#4A2C1A"/>'
    '<rect x="-6" y="8" width="12" height="14" fill="#E0AC69"/>'
    '<path d="M-44 60 Q-42 20 0 20 Q42 20 44 60Z" fill="#378ADD"/>'
    '<path d="M-8 20 L0 32 L8 20Z" fill="#E0AC69"/>'
    '<circle cx="0" cy="-6" r="19" fill="#E0AC69"/>'
    '<path d="M-19 -8 Q-19 -27 0 -27 Q19 -27 19 -8 Q8 -22 -6 -17 Q-14 -14 -19 -8Z" fill="#4A2C1A"/>'
    '<circle cx="-7" cy="-5" r="2" fill="#2C2C2A"/>'
    '<circle cx="7" cy="-5" r="2" fill="#2C2C2A"/>'
    '<path d="M-5 5 Q0 9 5 5" stroke="#8a3b2a" stroke-width="1.8" fill="none" stroke-linecap="round"/>'
    '</g></svg>'
)

REGULATOR_SVG = (
    '<svg viewBox="-58 -58 116 116" xmlns="http://www.w3.org/2000/svg">'
    '<defs><clipPath id="clip"><circle r="56"/></clipPath></defs>'
    '<circle r="56" fill="#B4B2A9"/>'
    '<g clip-path="url(#clip)">'
    '<rect x="-6" y="8" width="12" height="14" fill="#F1C27D"/>'
    '<path d="M-44 60 Q-42 20 0 20 Q42 20 44 60Z" fill="#5F5E5A"/>'
    '<path d="M-10 20 L0 36 L10 20Z" fill="#FFFFFF"/>'
    '<path d="M-3 25 L3 25 L5 46 L0 52 L-5 46Z" fill="#185FA5"/>'
    '<circle cx="0" cy="-6" r="19" fill="#F1C27D"/>'
    '<path d="M-19 -8 Q-21 -28 0 -28 Q21 -28 19 -8 Q16 -17 4 -19 Q-12 -19 -19 -8Z" fill="#888780"/>'
    '</g></svg>'
)

SUPERADMIN_SVG = (
    '<svg viewBox="-58 -58 116 116" xmlns="http://www.w3.org/2000/svg">'
    '<defs><clipPath id="clip"><circle r="56"/></clipPath></defs>'
    '<circle r="56" fill="#AFA9EC"/>'
    '<g clip-path="url(#clip)">'
    '<rect x="-6" y="8" width="12" height="14" fill="#C68642"/>'
    '<path d="M-44 60 Q-42 20 0 20 Q42 20 44 60Z" fill="#26215C"/>'
    '<path d="M-10 20 L0 38 L10 20Z" fill="#FFFFFF"/>'
    '<path d="M-3 25 L3 25 L5 46 L0 52 L-5 46Z" fill="#7F77DD"/>'
    '<circle cx="0" cy="-6" r="19" fill="#C68642"/>'
    '<path d="M-19 -8 Q-20 -28 0 -28 Q20 -28 19 -8 Q14 -18 0 -17 Q-14 -18 -19 -8Z" fill="#2C2C2A"/>'
    '<rect x="-15" y="-11" width="13" height="8" rx="3" fill="#1a1a1a"/>'
    '<rect x="2" y="-11" width="13" height="8" rx="3" fill="#1a1a1a"/>'
    '<path d="M-2 -8 L2 -8" stroke="#1a1a1a" stroke-width="1.5"/>'
    '</g></svg>'
)


def seed_role_avatars(apps, schema_editor):
    RoleAvatar = apps.get_model('authentication', 'RoleAvatar')
    items = [
        ('owner', 'Pemilik Kapal', '#FAC775', OWNER_SVG),
        ('captain', 'Nahkoda', '#378ADD', CAPTAIN_SVG),
        ('admin', 'Admin & Staf', '#9FE1CB', ADMIN_SVG),
        ('regulator', 'Pengawas Kuota', '#B4B2A9', REGULATOR_SVG),
        ('superadmin', 'Super Admin', '#AFA9EC', SUPERADMIN_SVG),
    ]
    for role, label, bg_hex, svg_content in items:
        RoleAvatar.objects.update_or_create(
            role=role,
            defaults={
                'label': label,
                'bg_hex': bg_hex,
                'svg_content': svg_content,
            },
        )


def unseed_role_avatars(apps, schema_editor):
    RoleAvatar = apps.get_model('authentication', 'RoleAvatar')
    RoleAvatar.objects.filter(
        role__in=['owner', 'captain', 'admin', 'regulator', 'superadmin']
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('authentication', '0002_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='RoleAvatar',
            fields=[
                (
                    'id',
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name='ID',
                    ),
                ),
                ('role', models.CharField(max_length=32, unique=True)),
                ('label', models.CharField(max_length=64)),
                ('bg_hex', models.CharField(default='#FAC775', max_length=16)),
                ('svg_content', models.TextField()),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'verbose_name': 'Role Avatar',
                'verbose_name_plural': 'Role Avatars',
            },
        ),
        migrations.RunPython(seed_role_avatars, unseed_role_avatars),
    ]
