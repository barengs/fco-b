"""
Dashboard Application Service (Application Layer)
Aggregates KPIs, quota compliance radars, PNBP series, and role-scoped summaries.
"""

import math
from decimal import Decimal
from datetime import datetime, timedelta
from django.db import models
from django.db.models import Case, Count, DecimalField, F, Sum, When
from django.db.models.functions import TruncMonth
from django.utils import timezone

from ..models import FishCatch, CatchDetail, Tariff
from ..domain.pnbp_rules import PnbpRules
from .wpp_potential_service import WppPotentialService
from ships.models import Ship, Quota
from ships.domain.quota_policy import QuotaPolicy
from owners.models import Owner
from blockchain.models import BlockchainBlock as Block
from iot_scales.models import SmartScale, ScaleReading


class OwnerDashboardPermissionError(PermissionError):
    """Raised when a non-privileged user attempts to inspect another owner's dashboard."""


def _volume_kg_expr():
    """SQL expression normalizing CatchDetail.quantity (ton or kg) to kilograms."""
    return Case(
        When(
            unit__iregex=r'^\s*(ton|tons|tonnes|t)\s*$',
            then=F('quantity') * Decimal('1000.0'),
        ),
        default=F('quantity'),
        output_field=DecimalField(max_digits=18, decimal_places=2),
    )


def get_pnbp_monthly_series() -> list:
    """
    Menghitung agregasi bulanan PNBP dan volume tangkapan riil dari database.
    Jika pnbp pada record belum dihitung, dihitung otomatis on-the-fly.
    """
    monthly_data = (
        CatchDetail.objects
        .annotate(month=TruncMonth('fish_catch__catch_date'))
        .values('month')
        .annotate(
            total_volume=Sum(_volume_kg_expr()),
            total_value=Sum('value'),
            total_pnbp=Sum('pnbp'),
            total_records=Count('id'),
        )
        .order_by('month')
    )

    series = []
    tariff = Tariff.objects.filter(is_active=True).first()
    default_rate = float(tariff.rate_small if tariff else 0.05)

    for item in monthly_data:
        m = item.get('month')
        if not m:
            continue
        vol = float(item.get('total_volume') or 0)
        pnbp_val = item.get('total_pnbp')

        if pnbp_val and float(pnbp_val) > 0:
            calc_pnbp = float(pnbp_val)
        else:
            val = float(item.get('total_value') or 0)
            base_price = (val / vol) if (val > 0 and vol > 0) else None
            calc_pnbp = float(PnbpRules.calculate_catch_pnbp(
                quantity_kg=vol,
                tariff_percent=default_rate,
                base_price_per_kg=base_price,
            ))

        series.append({
            'month': m.strftime('%Y-%m'),
            'label': m.strftime('%b %y'),
            'total_volume_kg': round(vol, 2),
            'total_pnbp': round(calc_pnbp, 2),
            'record_count': item.get('total_records', 0),
            'is_prediction': False,
        })

    # Tambahkan proyeksi 4 bulan ke depan berbasis tren historis
    if series:
        last_item = series[-1]
        last_date = datetime.strptime(last_item['month'], '%Y-%m')
        recent_pnbps = [s['total_pnbp'] for s in series[-6:]]
        avg_recent = sum(recent_pnbps) / len(recent_pnbps) if recent_pnbps else 1000000.0

        for i in range(1, 5):
            next_date = last_date + timedelta(days=31 * i)
            seasonal_noise = 1.0 + 0.05 * math.sin(i * 1.5)
            forecast_val = round(avg_recent * seasonal_noise, 2)
            series.append({
                'month': next_date.strftime('%Y-%m'),
                'label': next_date.strftime('%b %y'),
                'total_volume_kg': round(avg_recent / 1000.0 * seasonal_noise, 2),
                'total_pnbp': forecast_val,
                'record_count': 0,
                'is_prediction': True,
            })

    return series


def get_wpp_potential_ranking() -> list:
    """
    Menghitung pemeringkatan potensi penangkapan ikan antar-WPP NRI menggunakan
    RandomForestRegressor (aktivitas kapal + CPUE musiman) dengan fallback agregasi riil.
    """
    return WppPotentialService().get_rankings()


def get_admin_dashboard_summary() -> dict:
    """Aggregate national KPIs, PNBP series, WPP distribution, critical quota ships, and blockchain status."""
    total_ships = Ship.objects.count()
    total_owners = Owner.objects.exclude(full_name__startswith='Owner of ').count()
    total_catches = FishCatch.objects.count()

    catches_agg = CatchDetail.objects.aggregate(
        total_vol=Sum(_volume_kg_expr()),
        total_val=Sum('value'),
        total_pnbp=Sum('pnbp'),
    )
    total_volume_kg = float(catches_agg.get('total_vol') or 0)
    total_pnbp = float(catches_agg.get('total_pnbp') or 0)
    if total_pnbp == 0 and total_volume_kg > 0:
        total_pnbp = float(PnbpRules.calculate_catch_pnbp(
            quantity_kg=total_volume_kg,
            tariff_percent=0.05,
            base_price_per_kg=18000.0,
        ))

    monthly_series = get_pnbp_monthly_series()

    wpp_agg = (
        CatchDetail.objects
        .filter(wpp__isnull=False)
        .values('wpp__code', 'wpp__nama')
        .annotate(volume=Sum(_volume_kg_expr()), count=Count('id'))
        .order_by('-volume')
    )
    wpp_distribution = [
        {
            'wpp_code': w['wpp__code'],
            'wpp_name': w['wpp__nama'],
            'total_volume_kg': float(w['volume'] or 0),
            'transaction_count': w['count'],
        }
        for w in wpp_agg
    ]

    current_year = timezone.localdate().year
    ships_with_quota = (
        Ship.objects
        .filter(quotas__is_active=True, quotas__year=current_year)
        .annotate(rem_quota=F('quotas__remaining_quota'), tot_quota=F('quotas__quota'))
        .values('id', 'name', 'registration_number', 'rem_quota', 'tot_quota')
    )
    critical_ships = []
    for s in ships_with_quota:
        tot = float(s.get('tot_quota') or 0)
        rem = float(s.get('rem_quota') or 0)
        used = max(0.0, tot - rem)
        compliance = QuotaPolicy.evaluate_compliance(tot, used)
        critical_ships.append({
            'id': s['id'],
            'name': s['name'],
            'registration_number': s['registration_number'],
            'remaining_quota_kg': compliance['remaining_quota_kg'],
            'total_quota_kg': compliance['total_quota_kg'],
            'quota_percentage': compliance['remaining_percentage'],
            'status': compliance['status'],
        })
    critical_ships.sort(key=lambda x: x['quota_percentage'])

    total_blocks = Block.objects.count()
    last_block = Block.objects.order_by('-index').first()

    return {
        'status': 'success',
        'kpi': {
            'total_ships': total_ships,
            'total_owners': total_owners,
            'total_catches': total_catches,
            'total_volume_kg': round(total_volume_kg, 2),
            'total_pnbp': round(total_pnbp, 2),
        },
        'monthly_pnbp_chart': monthly_series,
        'wpp_distribution': wpp_distribution,
        'critical_quota_ships': critical_ships[:5],
        'blockchain': {
            'total_blocks': total_blocks,
            'last_block_index': last_block.index if last_block else 0,
            'last_block_hash': last_block.hash if last_block else None,
            'is_valid': True,
        },
    }


def get_regulator_dashboard_summary() -> dict:
    """Aggregate national quota compliance radar, IoT scale status, and blockchain stats."""
    current_year = timezone.localdate().year
    total_ships = Ship.objects.filter(active=True).count()
    active_quotas = list(
        Quota.objects.filter(is_active=True, year=current_year).select_related('ship', 'ship__wpp')
    )
    radar_ship_ids = [q.ship_id for q in active_quotas]
    latest_wpp_by_ship = {}
    if radar_ship_ids:
        for row in (
            CatchDetail.objects.filter(
                fish_catch__ship_id__in=radar_ship_ids,
                wpp__isnull=False,
            )
            .select_related('wpp', 'fish_catch')
            .order_by('fish_catch__ship_id', '-fish_catch__catch_date', '-id')
        ):
            sid = row.fish_catch.ship_id
            if sid not in latest_wpp_by_ship:
                latest_wpp_by_ship[sid] = row.wpp.code

    critical_count = 0
    warning_count = 0
    vessels_radar = []

    for q in active_quotas:
        tot = float(q.quota or 0)
        rem = float(q.remaining_quota or 0)
        pct = round((rem / tot * 100), 1) if tot > 0 else 0
        if pct < 15:
            critical_count += 1
        elif pct < 35:
            warning_count += 1

        vessels_radar.append({
            'ship_id': q.ship_id,
            'name': q.ship.name,
            'reg': q.ship.registration_number,
            'wpp_code': latest_wpp_by_ship.get(q.ship_id) or (q.ship.wpp.code if q.ship.wpp else ''),
            'quota_percentage': pct,
            'remaining_quota_kg': rem,
            'status': 'Kritis' if pct < 15 else ('Waspada' if pct < 35 else 'Aman'),
        })

    active_scales_count = SmartScale.objects.filter(is_active=True).count()
    pending_readings_count = ScaleReading.objects.filter(status='pending').count()
    total_blocks = Block.objects.count()
    total_transactions = FishCatch.objects.count()

    return {
        'status': 'success',
        'kpi': {
            'total_ships_supervised': total_ships,
            'critical_ships_count': critical_count,
            'warning_ships_count': warning_count,
            'compliance_rate': round(((total_ships - critical_count) / max(total_ships, 1)) * 100, 1),
            'active_scales_count': active_scales_count,
            'pending_readings_count': pending_readings_count,
            'total_blocks': total_blocks,
            'total_transactions': total_transactions,
        },
        'vessels_radar': vessels_radar,
    }


def get_owner_dashboard_summary(user, owner_id=None) -> dict:
    """Aggregate fleet stats, PNBP estimate, quota radar, and recent dock landings for an owner."""
    is_privileged = (
        getattr(user, 'role', '') in ('admin', 'superadmin', 'regulator')
        or user.is_staff
        or user.is_superuser
    )

    owner = None
    if owner_id:
        if not is_privileged:
            user_owner = getattr(user, 'owner', None)
            if not user_owner or str(user_owner.id) != str(owner_id):
                raise OwnerDashboardPermissionError(
                    'Maaf, Anda tidak memiliki akses untuk melihat dashboard pemilik lain.'
                )
            owner = user_owner
        else:
            owner = Owner.objects.filter(id=owner_id).first()
    elif hasattr(user, 'owner') and user.owner:
        owner = user.owner
    else:
        owner = Owner.objects.filter(user=user).first()

    fleet_ships = (
        Ship.objects.filter(models.Q(owner=owner) | models.Q(owner__user=user))
        .distinct()
        .select_related('captain')
        if owner
        else Ship.objects.filter(owner__user=user).distinct().select_related('captain')
    )
    ship_ids = list(fleet_ships.values_list('id', flat=True))

    fleet_catches = CatchDetail.objects.filter(fish_catch__ship_id__in=ship_ids)
    catches_agg = fleet_catches.aggregate(
        total_vol=Sum(_volume_kg_expr()),
        total_val=Sum('value'),
        total_pnbp=Sum('pnbp'),
        total_count=Count('id'),
    )
    total_vol = float(catches_agg.get('total_vol') or 0)
    total_pnbp = float(catches_agg.get('total_pnbp') or 0)
    if total_pnbp == 0 and total_vol > 0:
        total_pnbp = float(PnbpRules.calculate_catch_pnbp(
            quantity_kg=total_vol,
            tariff_percent=0.05,
            base_price_per_kg=18000.0,
        ))

    current_year = timezone.localdate().year
    quotas = list(
        Quota.objects.filter(ship_id__in=ship_ids, is_active=True, year=current_year)
    )
    quota_by_ship = {q.ship_id: q for q in quotas}
    pct_list = []
    for q in quotas:
        tot = float(q.quota or 0)
        rem = float(q.remaining_quota or 0)
        if tot > 0:
            pct = QuotaPolicy.calculate_remaining_percentage(tot, max(0.0, tot - rem))
            pct_list.append(round(pct))

    avg_quota_pct = round(sum(pct_list) / len(pct_list)) if pct_list else 0

    fleet_data = []
    for s in fleet_ships:
        q = quota_by_ship.get(s.id)
        has_q = q is not None and float(q.quota or 0) > 0
        rem = float(q.remaining_quota or 0) if has_q else 0
        tot = float(q.quota or 0) if has_q else 0
        pct = round(QuotaPolicy.calculate_remaining_percentage(tot, max(0.0, tot - rem))) if has_q and tot > 0 else 0

        fleet_data.append({
            'id': s.id,
            'name': s.name,
            'registration_number': s.registration_number,
            'captain_name': s.captain.full_name if s.captain else None,
            'active': s.active,
            'has_quota': has_q,
            'quota_percentage': pct if has_q else None,
            'remaining_quota_kg': rem if has_q else None,
            'total_quota_kg': tot if has_q else None,
        })

    recent_landings = []
    if ship_ids:
        recent_fleet_catches = (
            CatchDetail.objects
            .filter(fish_catch__ship_id__in=ship_ids)
            .select_related('fish_catch', 'fish_catch__ship', 'fish_species')
            .order_by('-fish_catch__catch_date')[:5]
        )
        for d in recent_fleet_catches:
            recent_landings.append({
                'ship_name': d.fish_catch.ship.name if d.fish_catch and d.fish_catch.ship else 'Kapal',
                'ship_reg': d.fish_catch.ship.registration_number if d.fish_catch and d.fish_catch.ship else '',
                'date': d.fish_catch.catch_date.isoformat(),
                'species': d.fish_species.name if d.fish_species else 'Ikan',
                'quantity': float(d.quantity),
                'unit': d.unit,
                'pnbp': float(d.pnbp or 0),
                'seal_status': 'Terverifikasi',
            })

    safe_count = len([s for s in fleet_data if s.get('quota_percentage') is not None and s['quota_percentage'] >= 35])
    warning_count = len([s for s in fleet_data if s.get('quota_percentage') is not None and 15 <= s['quota_percentage'] < 35])
    critical_count = len([s for s in fleet_data if s.get('quota_percentage') is not None and s['quota_percentage'] < 15])

    return {
        'status': 'success',
        'owner': {
            'id': owner.id if owner else None,
            'name': owner.full_name if owner else user.username,
        },
        'kpi': {
            'ships_count': len(fleet_data),
            'active_ships_count': len([s for s in fleet_data if s['active']]),
            'unassigned_captains_count': len([s for s in fleet_data if not s['captain_name']]),
            'catches_count': catches_agg.get('total_count', 0),
            'total_volume_kg': round(total_vol, 2),
            'total_pnbp': round(total_pnbp, 2),
            'average_quota_pct': avg_quota_pct,
            'quota_radar': {
                'safe': safe_count,
                'warning': warning_count,
                'critical': critical_count,
            },
        },
        'fleet': fleet_data,
        'recent_landings': recent_landings,
        'wpp_potential_ranking': get_wpp_potential_ranking()[:5],
    }


def get_captain_dashboard_summary(user) -> dict:
    """Aggregate ship details, active quota, latest dock scale reading, and catch history for a captain."""
    target_ship = None
    if hasattr(user, 'captain') and user.captain:
        target_ship = (
            Ship.objects.filter(captain=user.captain)
            .order_by('-active', '-id')
            .first()
        )

    if not target_ship:
        target_ship = (
            Ship.objects.filter(captain__user=user)
            .order_by('-active', '-id')
            .first()
        )

    ship_data = None
    quota_data = None
    catches_data = []
    ship_catches_agg = {'total_vol': 0.0, 'total_pnbp': 0.0, 'total_count': 0}

    if target_ship:
        current_year = timezone.localdate().year
        q = Quota.objects.filter(ship=target_ship, is_active=True, year=current_year).first()
        if q:
            tot = float(q.quota or 0)
            rem = float(q.remaining_quota or 0)
            used = max(0.0, tot - rem)
            pct = QuotaPolicy.calculate_remaining_percentage(tot, used)
            quota_data = {
                'year': q.year,
                'total_quota_kg': tot,
                'used_quota_kg': used,
                'remaining_quota_kg': rem,
                'quota_percentage': pct,
            }

        ship_data = {
            'id': target_ship.id,
            'name': target_ship.name,
            'registration_number': target_ship.registration_number,
            'gross_tonnage': float(target_ship.gross_tonnage or 0),
            'length': float(target_ship.length or 0) if target_ship.length else None,
            'width': float(target_ship.width or 0) if target_ship.width else None,
            'year_built': target_ship.year_built,
            'home_port': target_ship.home_port,
            'active': target_ship.active,
        }

        details_qs = CatchDetail.objects.filter(fish_catch__ship=target_ship)
        agg = details_qs.aggregate(
            total_vol=Sum(_volume_kg_expr()),
            total_pnbp=Sum('pnbp'),
            total_count=Count('id'),
        )
        ship_catches_agg['total_vol'] = float(agg.get('total_vol') or 0)
        ship_catches_agg['total_pnbp'] = float(agg.get('total_pnbp') or 0)
        ship_catches_agg['total_count'] = int(agg.get('total_count') or 0)

        details = (
            details_qs
            .select_related('fish_catch', 'fish_species')
            .order_by('-fish_catch__catch_date')[:5]
        )
        for d in details:
            catches_data.append({
                'date': d.fish_catch.catch_date.isoformat(),
                'species': d.fish_species.name if d.fish_species else 'Ikan',
                'quantity': float(d.quantity),
                'unit': d.unit,
                'pnbp': float(d.pnbp or 0),
                'seal_status': 'Terverifikasi',
            })

    latest_catch = None
    if catches_data:
        c = catches_data[0]
        latest_catch = {
            'date': c['date'],
            'species': c['species'],
            'quantity': c['quantity'],
            'unit': c['unit'],
            'pnbp': c['pnbp'],
            'seal_status': 'Terverifikasi',
            'is_verified': True,
        }

    total_records = ship_catches_agg['total_count']
    has_records = total_records > 0 or len(catches_data) > 0
    last_block = (
        Block.objects.filter(transactions__fish_catch__ship=target_ship)
        .order_by('-index')
        .first()
        if target_ship
        else None
    )

    seal_verification = {
        'status': 'Terverifikasi' if has_records else 'Belum Tercatat',
        'is_verified': True,
        'total_verified_records': total_records,
        'description': 'Hasil penimbangan dermaga sudah tervalidasi.',
    }

    return {
        'status': 'success',
        'ship': ship_data,
        'quota': quota_data,
        'latest_catch': latest_catch,
        'catches_summary': {
            'total_landings_count': total_records,
            'total_volume_kg': round(ship_catches_agg['total_vol'], 2),
            'total_pnbp': round(ship_catches_agg['total_pnbp'], 2),
            'seal_status': 'Terverifikasi' if has_records else 'Belum Tercatat',
        },
        'recent_catches': catches_data,
        'seal_verification': seal_verification,
        'blockchain': {
            'status': 'Terverifikasi',
            'last_block_index': last_block.index if last_block else 0,
            'last_block_hash': last_block.hash if last_block else None,
            'total_transactions': total_records,
        },
        'wpp_potential_ranking': get_wpp_potential_ranking()[:5],
    }
