"""
Canonical Menu & RBAC Resolution Helpers.
Provides single-source-of-truth menu catalog across portals and resolves
user permissions from database RoleMenu assignments (with automatic full access
for Super Administrators).
"""

from typing import Any, Dict, Iterable, List, Optional, Sequence
from django.db.models import Q


SYSTEM_ROLES: Sequence[Dict[str, str]] = (
    {
        'name': 'superadmin',
        'description': 'Pengelola utama sistem yang otomatis memiliki akses penuh ke seluruh halaman dan pengaturan.',
    },
    {
        'name': 'admin',
        'description': 'Petugas lapangan dan dermaga yang mencatat hasil timbangan, memeriksa data kapal, serta mengelola laporan tangkapan.',
    },
    {
        'name': 'regulator',
        'description': 'Pengawas resmi KKP yang memeriksa kepatuhan kuota kapal, melihat perkiraan kuota, dan memeriksa keaslian data tangkapan.',
    },
    {
        'name': 'owner',
        'description': 'Pemilik kapal yang mengelola daftar kapal miliknya, menugaskan nahkoda, dan memantau hasil tangkapan serta tagihan PNBP.',
    },
    {
        'name': 'captain',
        'description': 'Nahkoda yang memantau sisa kuota dan kondisi kapal yang dipimpinnya serta melihat riwayat tangkapan.',
    },
)

LEGACY_ROLE_PLACEHOLDER_DESCRIPTIONS = {
    'super administrator dengan kendali penuh tata kelola sistem',
    'staf administrator pelayanan dan operasional',
    'pengawas / inspektur kuota perikanan',
    'pemilik kapal',
    'nahkoda kapal',
    'administrator',
    'pengawas',
    'regulator',
    'owner',
    'captain',
    'nahkoda',
    'pemilik',
}

SUPERADMIN_EXCLUSIVE_URLS = (
    '/admin/users',
    '/admin/roles',
    '/admin/quota',
    '/admin/blockchain',
    '/admin/iot-devices',
)

CANONICAL_MENUS: Sequence[Dict[str, Any]] = (
    # Operasional Staf & Modul RBAC Bersama
    {'name': 'Beranda Staf', 'url': '/staff', 'icon': 'LayoutDashboard', 'order': 1},
    {'name': 'Kapal', 'url': '/admin/ships', 'icon': 'Ship', 'order': 2},
    {'name': 'Pemilik Kapal', 'url': '/admin/owners', 'icon': 'Building2', 'order': 3},
    {'name': 'Nahkoda', 'url': '/admin/captains', 'icon': 'Anchor', 'order': 4},
    {'name': 'Laporan Tangkapan', 'url': '/admin/catches', 'icon': 'ClipboardList', 'order': 5},
    {'name': 'Spesies Ikan', 'url': '/admin/species', 'icon': 'Fish', 'order': 6},
    {'name': 'Wilayah (WPP)', 'url': '/admin/areas', 'icon': 'MapPin', 'order': 7},
    {'name': 'Timbangan IoT', 'url': '/staff/scales', 'icon': 'Scale', 'order': 8},
    # Portal Pengawasan (Regulator)
    {'name': 'Beranda Regulator', 'url': '/regulator', 'icon': 'LayoutDashboard', 'order': 10},
    {'name': 'Audit Kuota', 'url': '/regulator/audit', 'icon': 'FileCheck', 'order': 11},
    {'name': 'Prediksi Kuota AI', 'url': '/regulator/predict-quota', 'icon': 'Brain', 'order': 12},
    {'name': 'Verifikasi Blockchain', 'url': '/regulator/verify', 'icon': 'Link2', 'order': 13},
    # Portal Pemilik Kapal (Owner)
    {'name': 'Beranda Pemilik Kapal', 'url': '/owner', 'icon': 'LayoutDashboard', 'order': 20},
    {'name': 'Armada Kapal', 'url': '/owner/fleet', 'icon': 'Ship', 'order': 21},
    {'name': 'Nahkoda Armada', 'url': '/owner/captains', 'icon': 'Anchor', 'order': 22},
    {'name': 'Laporan Tangkapan Pemilik', 'url': '/owner/catches', 'icon': 'ClipboardList', 'order': 23},
    # Portal Nahkoda (Captain)
    {'name': 'Beranda Nahkoda', 'url': '/captain', 'icon': 'LayoutDashboard', 'order': 30},
    {'name': 'Riwayat Tangkapan Nahkoda', 'url': '/captain/catches', 'icon': 'ClipboardList', 'order': 31},
    {'name': 'Kapal Saya', 'url': '/captain/ship', 'icon': 'Ship', 'order': 32},
    # Portal Tata Kelola Sistem (Super Admin)
    {'name': 'Beranda Super Admin', 'url': '/admin', 'icon': 'LayoutDashboard', 'order': 40},
    {'name': 'Kuota & PNBP', 'url': '/admin/quota', 'icon': 'BarChart3', 'order': 41},
    {'name': 'Blockchain', 'url': '/admin/blockchain', 'icon': 'Link2', 'order': 42},
    {'name': 'Perangkat IoT', 'url': '/admin/iot-devices', 'icon': 'Cpu', 'order': 43},
    {'name': 'Manajemen Pengguna', 'url': '/admin/users', 'icon': 'Users', 'order': 44},
    {'name': 'Peran & Hak Akses', 'url': '/admin/roles', 'icon': 'KeyRound', 'order': 45},
)

RBAC_MODULE_URL_MAP: Dict[str, str] = {
    '/scales': 'scales',
    '/staff/scales': 'scales',
    '/admin/scales': 'scales',
    '/regulator/scales': 'scales',
    '/catches': 'catches',
    '/staff/catches': 'catches',
    '/admin/catches': 'catches',
    '/ships': 'ships',
    '/staff/ships': 'ships',
    '/admin/ships': 'ships',
    '/owners': 'owners',
    '/staff/owners': 'owners',
    '/admin/owners': 'owners',
    '/captains': 'captains',
    '/staff/captains': 'captains',
    '/admin/captains': 'captains',
    '/species': 'species',
    '/staff/species': 'species',
    '/admin/species': 'species',
    '/areas': 'areas',
    '/staff/areas': 'areas',
    '/admin/areas': 'areas',
}


def normalize_menu_url(url: Optional[str]) -> str:
    """Normalize a frontend route path without query string or trailing slashes."""
    if not url:
        return ''
    clean = str(url).split('?')[0].split('#')[0].strip().rstrip('/')
    if not clean:
        return '/'
    return clean if clean.startswith('/') else f'/{clean}'


def resolve_rbac_module_key(url: Optional[str]) -> Optional[str]:
    """Map prefix-variant RBAC module URLs (e.g. /admin/ships & /staff/ships) to one key."""
    clean = normalize_menu_url(url).lower()
    if not clean or clean == '/':
        return None
    if clean in RBAC_MODULE_URL_MAP:
        return RBAC_MODULE_URL_MAP[clean]
    for route_path, key in RBAC_MODULE_URL_MAP.items():
        if clean.startswith(f'{route_path}/'):
            return key
    return None


def normalize_canonical_role_key(role_name: Optional[str]) -> str:
    """Normalize raw role names/aliases into canonical role keys."""
    raw = (role_name or '').strip().lower().replace('-', '_').replace(' ', '_')
    cleaned = '_'.join(part for part in raw.split('_') if part)
    if not cleaned:
        return ''
    if cleaned in ('superadmin', 'super_admin', 'super_administrator'):
        return 'superadmin'
    if cleaned in ('owner', 'pemilik', 'pemilik_kapal'):
        return 'owner'
    if cleaned in ('captain', 'nahkoda'):
        return 'captain'
    if cleaned in ('regulator', 'pengawas'):
        return 'regulator'
    if cleaned in ('admin', 'staff', 'staf', 'staf_lapangan'):
        return 'admin'
    return 'custom'


def _matches_url_prefix(norm_url: str, prefix: str) -> bool:
    return norm_url == prefix or norm_url.startswith(f'{prefix}/')


def is_menu_allowed_for_role(role_name: Optional[str], menu_url: Optional[str]) -> bool:
    """
    Validate Role-Domain Compatibility Matrix for menu assignments and runtime filtering.
    Matches frontend isMenuAllowedForRole contract.
    """
    role_key = normalize_canonical_role_key(role_name)
    if not role_key:
        return False
    if role_key == 'superadmin':
        return True

    norm_url = normalize_menu_url(menu_url).lower()
    if not norm_url or norm_url == '/':
        return False

    if role_key == 'owner':
        return _matches_url_prefix(norm_url, '/owner')
    if role_key == 'captain':
        return _matches_url_prefix(norm_url, '/captain')
    if role_key == 'regulator':
        return _matches_url_prefix(norm_url, '/regulator') or (
            resolve_rbac_module_key(norm_url) == 'scales'
        )

    # 'admin' / 'custom': all active routes except Super Admin-exclusive governance routes
    return not any(_matches_url_prefix(norm_url, excl) for excl in SUPERADMIN_EXCLUSIVE_URLS)


def cleanup_incompatible_role_menus(role_menu_model=None) -> int:
    """Idempotently delete invalid cross-portal RoleMenu rows."""
    if role_menu_model is None:
        from .models import RoleMenu as DefaultRoleMenu

        role_menu_model = DefaultRoleMenu

    incompatible_ids: List[int] = []
    for rm in role_menu_model.objects.select_related('role', 'menu').all():
        if not is_menu_allowed_for_role(rm.role.name, rm.menu.url):
            incompatible_ids.append(rm.id)

    if not incompatible_ids:
        return 0

    role_menu_model.objects.filter(id__in=incompatible_ids).delete()
    return len(incompatible_ids)


def is_superadmin_user(
    user,
    *,
    role_names: Optional[Sequence[str]] = None,
) -> bool:
    """Return True if the user holds Super Admin authority by flag, role field, or UserRole."""
    if not user or not getattr(user, 'is_authenticated', False):
        return False
    if getattr(user, 'is_superuser', False):
        return True
    raw_role = (getattr(user, 'role', '') or '').strip().lower()
    if raw_role in ('superadmin', 'super_admin'):
        return True
    if role_names is not None:
        return any(
            (name or '').strip().lower() in ('superadmin', 'super_admin')
            for name in role_names
        )
    if hasattr(user, 'userrole_set'):
        return user.userrole_set.filter(
            Q(role__name__iexact='superadmin') | Q(role__name__iexact='super_admin')
        ).exists()
    return False


def get_effective_user_role_names(user) -> List[str]:
    """
    Resolve effective RBAC role names for permission lookup.
    Prefers explicit UserRole assignments; falls back to CustomUser.role.
    """
    if hasattr(user, 'userrole_set'):
        assigned = [
            name
            for name in user.userrole_set.values_list('role__name', flat=True)
            if name
        ]
        if assigned:
            return assigned
    raw_role = (getattr(user, 'role', '') or '').strip()
    return [raw_role] if raw_role else []


def ensure_canonical_menus(menu_model=None) -> int:
    """
    Idempotently create missing canonical menu entries without duplicating URLs
    or forcing RoleMenu permissions onto non-superadmin roles.
    """
    if menu_model is None:
        from .models import Menu as DefaultMenu

        menu_model = DefaultMenu

    existing_urls = set()
    existing_modules = set()
    for m in menu_model.objects.filter(is_active=True).only('id', 'url'):
        norm = normalize_menu_url(m.url).lower()
        if norm:
            existing_urls.add(norm)
        mod_key = resolve_rbac_module_key(m.url)
        if mod_key:
            existing_modules.add(mod_key)

    created_menus = 0
    for m_data in CANONICAL_MENUS:
        norm_url = normalize_menu_url(m_data['url']).lower()
        mod_key = resolve_rbac_module_key(norm_url)
        if norm_url in existing_urls:
            continue
        if mod_key and mod_key in existing_modules:
            continue

        menu_model.objects.create(
            name=m_data['name'],
            url=normalize_menu_url(m_data['url']),
            icon=m_data['icon'],
            order=m_data['order'],
            is_active=True,
        )
        created_menus += 1
        existing_urls.add(norm_url)
        if mod_key:
            existing_modules.add(mod_key)

    return created_menus


def ensure_canonical_menus_and_roles(role_model=None, menu_model=None) -> Dict[str, int]:
    """
    Idempotently create missing system roles and canonical menu entries
    without duplicating URLs or forcing RoleMenu permissions onto non-superadmin roles.
    """
    if role_model is None or menu_model is None:
        from .models import Menu as DefaultMenu, Role as DefaultRole

        role_model = role_model or DefaultRole
        menu_model = menu_model or DefaultMenu

    created_roles = 0
    for r_data in SYSTEM_ROLES:
        existing_role = (
            role_model.objects.filter(name__iexact=r_data['name']).order_by('id').first()
        )
        if existing_role is None:
            role_model.objects.create(
                name=r_data['name'],
                description=r_data['description'],
            )
            created_roles += 1
        else:
            current_desc = (existing_role.description or '').strip()
            if not current_desc or current_desc.lower() in LEGACY_ROLE_PLACEHOLDER_DESCRIPTIONS:
                existing_role.description = r_data['description']
                existing_role.save(update_fields=['description'])

    created_menus = ensure_canonical_menus(menu_model=menu_model)
    return {'created_roles': created_roles, 'created_menus': created_menus}


def deduplicate_active_menus(menu_model=None, role_menu_model=None) -> int:
    """
    Safely merge duplicate active Menu rows sharing the same normalized URL,
    repointing any existing RoleMenu relations onto the lowest-ID canonical row.
    """
    if menu_model is None or role_menu_model is None:
        from .models import Menu as DefaultMenu, RoleMenu as DefaultRoleMenu

        menu_model = menu_model or DefaultMenu
        role_menu_model = role_menu_model or DefaultRoleMenu

    canonical_by_url: Dict[str, Any] = {}
    merged_count = 0

    for menu in menu_model.objects.filter(is_active=True).order_by('order', 'id'):
        norm_url = normalize_menu_url(menu.url).lower()
        if not norm_url or norm_url == '/':
            continue

        keeper = canonical_by_url.get(norm_url)
        if keeper is None:
            canonical_by_url[norm_url] = menu
            continue

        for rm in role_menu_model.objects.filter(menu=menu).select_related('role'):
            existing_target = role_menu_model.objects.filter(
                role=rm.role, menu=keeper
            ).first()
            if existing_target:
                existing_target.can_view = existing_target.can_view or rm.can_view
                existing_target.can_create = existing_target.can_create or rm.can_create
                existing_target.can_edit = existing_target.can_edit or rm.can_edit
                existing_target.can_delete = existing_target.can_delete or rm.can_delete
                existing_target.save(
                    update_fields=['can_view', 'can_create', 'can_edit', 'can_delete']
                )
                rm.delete()
            else:
                rm.menu = keeper
                rm.save(update_fields=['menu'])

        menu.delete()
        merged_count += 1

    return merged_count


def get_superadmin_system_menus() -> List[Dict[str, Any]]:
    """Return full system menu access for Super Admin (active DB menus + catalog fallback)."""
    from .models import Menu

    result: List[Dict[str, Any]] = []
    seen_urls = set()

    for m in Menu.objects.filter(is_active=True).order_by('order', 'id'):
        norm_url = normalize_menu_url(m.url).lower()
        if norm_url and norm_url in seen_urls:
            continue
        if norm_url:
            seen_urls.add(norm_url)
        result.append(
            {
                'name': m.name,
                'url': m.url or '',
                'icon': m.icon or '',
                'can_view': True,
                'can_create': True,
                'can_edit': True,
                'can_delete': True,
            }
        )

    for c in CANONICAL_MENUS:
        norm_url = normalize_menu_url(c['url']).lower()
        if norm_url not in seen_urls:
            seen_urls.add(norm_url)
            result.append(
                {
                    'name': c['name'],
                    'url': c['url'],
                    'icon': c['icon'],
                    'can_view': True,
                    'can_create': True,
                    'can_edit': True,
                    'can_delete': True,
                }
            )

    return result


def get_user_permitted_menus(
    user,
    *,
    role_names: Optional[Sequence[str]] = None,
    is_superadmin: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    """
    Build the menu permission list for login/profile payloads.
    - superadmin: automatic full access granted by the system.
    - all other roles: strictly derived from RoleMenu entries (empty list if unassigned).
    """
    if not user or not getattr(user, 'is_authenticated', False):
        return []

    resolved_is_superadmin = (
        is_superadmin
        if is_superadmin is not None
        else is_superadmin_user(user, role_names=role_names)
    )
    if resolved_is_superadmin:
        return get_superadmin_system_menus()

    from .models import RoleMenu

    effective_roles = (
        list(role_names)
        if role_names is not None
        else get_effective_user_role_names(user)
    )
    if not effective_roles:
        return []

    role_filter = Q()
    for name in effective_roles:
        role_filter |= Q(role__name__iexact=name.strip())

    rms = (
        RoleMenu.objects.filter(role_filter, can_view=True, menu__is_active=True)
        .select_related('role', 'menu')
        .order_by('menu__order', 'id')
    )

    by_url: Dict[str, Dict[str, Any]] = {}
    ordered_keys: List[str] = []

    for rm in rms:
        if not is_menu_allowed_for_role(rm.role.name, rm.menu.url):
            continue
        norm_url = normalize_menu_url(rm.menu.url).lower() or f'menu:{rm.menu_id}'
        if norm_url not in by_url:
            by_url[norm_url] = {
                'name': rm.menu.name,
                'url': rm.menu.url or '',
                'icon': rm.menu.icon or '',
                'can_view': bool(rm.can_view),
                'can_create': bool(rm.can_create),
                'can_edit': bool(rm.can_edit),
                'can_delete': bool(rm.can_delete),
            }
            ordered_keys.append(norm_url)
        else:
            existing = by_url[norm_url]
            existing['can_view'] = existing['can_view'] or bool(rm.can_view)
            existing['can_create'] = existing['can_create'] or bool(rm.can_create)
            existing['can_edit'] = existing['can_edit'] or bool(rm.can_edit)
            existing['can_delete'] = existing['can_delete'] or bool(rm.can_delete)

    return [by_url[k] for k in ordered_keys]


def check_configured_role_menu_permission(
    user,
    *,
    module_keys: Iterable[str] = (),
    url_paths: Iterable[str] = (),
    method: str = 'GET',
) -> Optional[bool]:
    """
    Evaluate CRUD permission when the user's role has explicit RoleMenu rules.
    Returns:
      - True if allowed (including always for superadmin)
      - False if the role has explicit RoleMenu configuration that does not grant this action
      - None if the user's role currently has zero RoleMenu assignments (no DB rules yet)
    """
    if is_superadmin_user(user):
        return True

    from .models import RoleMenu

    role_names = get_effective_user_role_names(user)
    if not role_names:
        return None

    role_filter = Q()
    for name in role_names:
        role_filter |= Q(role__name__iexact=name.strip())

    role_menus = list(
        RoleMenu.objects.filter(role_filter, menu__is_active=True).select_related('role', 'menu')
    )
    if not role_menus:
        return None

    target_modules = {k.lower() for k in module_keys}
    target_urls = {normalize_menu_url(u).lower() for u in url_paths if u}

    matched: List[Any] = []
    for rm in role_menus:
        if not is_menu_allowed_for_role(rm.role.name, rm.menu.url):
            continue
        rm_url = normalize_menu_url(rm.menu.url).lower()
        rm_mod = resolve_rbac_module_key(rm_url)
        if rm_url in target_urls or (rm_mod and rm_mod in target_modules):
            matched.append(rm)

    if not matched:
        return False

    upper_method = (method or 'GET').upper()
    if upper_method in ('GET', 'HEAD', 'OPTIONS'):
        return any(bool(rm.can_view) for rm in matched)
    if upper_method == 'POST':
        return any(bool(rm.can_view) and bool(rm.can_create) for rm in matched)
    if upper_method in ('PUT', 'PATCH'):
        return any(bool(rm.can_view) and bool(rm.can_edit) for rm in matched)
    if upper_method == 'DELETE':
        return any(bool(rm.can_view) and bool(rm.can_delete) for rm in matched)
    return any(bool(rm.can_view) for rm in matched)
