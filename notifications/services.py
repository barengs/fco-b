from datetime import timedelta
from typing import Any, Dict, Iterable, Optional

from django.db.models import Q
from django.utils import timezone

from owners.models import CustomUser
from .models import Notification


def format_rupiah_natural(amount: float) -> str:
    """Format Indonesian Rupiah concisely for notification copy."""
    val = float(amount or 0)
    if val >= 1_000_000_000:
        return f"Rp {val / 1_000_000_000:.1f} M".replace(".", ",")
    if val >= 1_000_000:
        return f"Rp {val / 1_000_000:.1f} jt".replace(".", ",")
    return f"Rp {round(val):,}".replace(",", ".")


def format_weight_natural(quantity: float, unit: str = "kg") -> str:
    """Format weight cleanly (e.g. '420 kg' or '1,5 ton')."""
    qty = float(quantity or 0)
    unit_clean = (unit or "kg").strip().lower()
    if unit_clean in ("ton", "tons", "tonnes"):
        qty_kg = qty * 1000.0
    else:
        qty_kg = qty

    if qty_kg >= 1000:
        tons = qty_kg / 1000.0
        if tons.is_integer():
            return f"{int(tons)} ton"
        return f"{tons:.1f} ton".replace(".", ",")

    if qty_kg.is_integer():
        return f"{int(qty_kg):,} kg".replace(",", ".")
    return f"{qty_kg:,.1f} kg".replace(",", ".")


def _resolve_role_key(user: CustomUser) -> str:
    role = (getattr(user, "role", "") or "").lower()
    if getattr(user, "is_superuser", False) or role in ("superadmin", "super_admin"):
        return "superadmin"
    if role == "admin":
        return "admin"
    if role == "regulator":
        return "regulator"
    if role == "captain":
        return "captain"
    return "owner"


def _get_role_action_url(user: CustomUser, routes: Dict[str, str]) -> str:
    role_key = _resolve_role_key(user)
    return routes.get(role_key, routes.get("default", ""))


def _get_users_for_roles(*roles: str) -> Iterable[CustomUser]:
    query = Q(is_active=True) & Q(role__in=roles)
    if "superadmin" in roles:
        query = query | Q(is_active=True, is_superuser=True)
    return CustomUser.objects.filter(query).distinct()


def create_notification(
    recipient: Optional[CustomUser],
    *,
    title: str,
    message: str,
    category: str = "info",
    severity: str = "info",
    action_url: str = "",
    dedupe_key: str = "",
    dedupe_within_hours: Optional[int] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Optional[Notification]:
    """Create a notification for a user, avoiding duplicates when `dedupe_key` is set."""
    if not recipient or not getattr(recipient, "is_active", False):
        return None

    if dedupe_key:
        qs = Notification.objects.filter(recipient=recipient, dedupe_key=dedupe_key)
        if dedupe_within_hours is not None:
            cutoff = timezone.now() - timedelta(hours=dedupe_within_hours)
            existing = qs.filter(created_at__gte=cutoff).first()
        else:
            existing = qs.first()
        if existing:
            return existing

    return Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        category=category,
        severity=severity,
        action_url=action_url,
        dedupe_key=dedupe_key,
        metadata=metadata or {},
    )


def notify_catch_recorded(catch_detail) -> None:
    """Send natural notifications to owner, captain, and admin/staff on a new catch detail."""
    fish_catch = getattr(catch_detail, "fish_catch", None)
    ship = getattr(fish_catch, "ship", None) if fish_catch else None
    if not ship:
        return

    species_name = (
        catch_detail.fish_species.name
        if getattr(catch_detail, "fish_species", None)
        else "ikan tangkapan"
    )
    weight_str = format_weight_natural(catch_detail.quantity, catch_detail.unit)
    pnbp_val = float(getattr(catch_detail, "pnbp", 0) or 0)
    pnbp_part = (
        f" Tagihan PNBP {format_rupiah_natural(pnbp_val)}."
        if pnbp_val > 0
        else ""
    )

    # 1. Owner notification
    owner_user = getattr(getattr(ship, "owner", None), "user", None)
    if owner_user:
        create_notification(
            owner_user,
            title="Tangkapan baru masuk",
            message=f"{ship.name} baru bongkar {weight_str} {species_name}.{pnbp_part}",
            category="catch",
            severity="success",
            action_url="/owner/catches",
            dedupe_key=f"catch-owner-{catch_detail.id}",
            metadata={"ship_id": ship.id, "catch_id": fish_catch.id},
        )

    # 2. Captain notification
    captain_user = getattr(getattr(ship, "captain", None), "user", None)
    if captain_user:
        create_notification(
            captain_user,
            title="Hasil timbang sudah masuk",
            message=f"Hasil tangkapan {weight_str} {species_name} untuk {ship.name} sudah masuk laporan.",
            category="catch",
            severity="success",
            action_url="/captain/catches",
            dedupe_key=f"catch-captain-{catch_detail.id}",
            metadata={"ship_id": ship.id, "catch_id": fish_catch.id},
        )

    # 3. Admin & Staff notifications
    for admin_user in _get_users_for_roles("superadmin", "admin"):
        create_notification(
            admin_user,
            title="Laporan tangkapan baru",
            message=f"{ship.name} mencatat {weight_str} {species_name}.{pnbp_part}",
            category="catch",
            severity="info",
            action_url=_get_role_action_url(
                admin_user,
                {"superadmin": "/admin/catches", "admin": "/staff/catches"},
            ),
            dedupe_key=f"catch-admin-{catch_detail.id}",
            metadata={"ship_id": ship.id, "catch_id": fish_catch.id},
        )


def notify_quota_threshold(quota_obj) -> None:
    """Notify owner, captain, regulator, and superadmin when a ship's quota is low or empty."""
    ship = getattr(quota_obj, "ship", None)
    if not ship or not getattr(quota_obj, "is_active", True):
        return

    total = float(quota_obj.quota or 0)
    remaining = float(quota_obj.remaining_quota or 0)
    if total <= 0:
        return

    pct = max(0.0, (remaining / total) * 100.0)
    is_empty = remaining <= 0
    is_low = pct <= 15.0

    if not is_empty and not is_low:
        return

    severity = "critical" if is_empty else "warning"
    rem_str = format_weight_natural(max(0.0, remaining), "kg")
    state_key = "empty" if is_empty else "low"
    dedupe_base = f"quota-{state_key}-{ship.id}-{quota_obj.year}"

    owner_user = getattr(getattr(ship, "owner", None), "user", None)
    if owner_user:
        create_notification(
            owner_user,
            title=f"Kuota {ship.name} habis" if is_empty else f"Kuota {ship.name} menipis",
            message=(
                f"Kuota {ship.name} tahun {quota_obj.year} sudah habis. Hubungi pengawas untuk penyesuaian."
                if is_empty
                else f"Kuota {ship.name} tinggal {pct:.0f}% ({rem_str} lagi)."
            ),
            category="quota",
            severity=severity,
            action_url="/owner/fleet",
            dedupe_key=f"{dedupe_base}-owner",
            dedupe_within_hours=24,
            metadata={"ship_id": ship.id, "quota_pct": round(pct, 1)},
        )

    captain_user = getattr(getattr(ship, "captain", None), "user", None)
    if captain_user:
        create_notification(
            captain_user,
            title="Kuota kapal sudah habis" if is_empty else "Sisa kuota kapal menipis",
            message=(
                f"Kuota {ship.name} untuk tahun {quota_obj.year} sudah habis."
                if is_empty
                else f"Sisa kuota {ship.name} tinggal {pct:.0f}% ({rem_str} lagi)."
            ),
            category="quota",
            severity=severity,
            action_url="/captain/ship",
            dedupe_key=f"{dedupe_base}-captain",
            dedupe_within_hours=24,
            metadata={"ship_id": ship.id, "quota_pct": round(pct, 1)},
        )

    for gov_user in _get_users_for_roles("superadmin", "regulator"):
        create_notification(
            gov_user,
            title=f"Kuota {ship.name} kritis" if not is_empty else f"Kuota {ship.name} habis",
            message=(
                f"Kuota {ship.name} tahun {quota_obj.year} sudah habis (0 kg)."
                if is_empty
                else f"Sisa kuota {ship.name} tinggal {pct:.0f}% ({rem_str} lagi)."
            ),
            category="quota",
            severity=severity,
            action_url=_get_role_action_url(
                gov_user,
                {"superadmin": "/admin/quota?tab=quota", "regulator": "/regulator/audit"},
            ),
            dedupe_key=f"{dedupe_base}-gov",
            dedupe_within_hours=24,
            metadata={"ship_id": ship.id, "quota_pct": round(pct, 1)},
        )


def notify_quota_added(
    quota_obj,
    *,
    added_amount: float = 0.0,
    is_new: bool = False,
) -> None:
    """Notify ship owner and captain when a new quota is assigned or increased."""
    ship = getattr(quota_obj, "ship", None)
    if not ship or not getattr(quota_obj, "is_active", True):
        return

    total = float(quota_obj.quota or 0)
    remaining = float(quota_obj.remaining_quota or 0)
    if total <= 0:
        return

    total_str = format_weight_natural(total, "kg")
    rem_str = format_weight_natural(max(0.0, remaining), "kg")
    added_str = format_weight_natural(added_amount, "kg") if added_amount > 0 else total_str

    if is_new:
        owner_title = "Kuota baru ditambahkan"
        owner_msg = f"Kuota baru sebesar {total_str} untuk {ship.name} tahun {quota_obj.year} sudah aktif."
        captain_title = "Kuota baru untuk kapal"
        captain_msg = f"Kuota kapal {ship.name} tahun {quota_obj.year} sebesar {total_str} sudah aktif dan siap dipakai."
    elif added_amount > 0:
        owner_title = "Kuota kapal ditambah"
        owner_msg = (
            f"Ada tambahan kuota {added_str} untuk {ship.name}. "
            f"Total kuota tahun {quota_obj.year} sekarang {total_str}."
        )
        captain_title = "Kuota kapal ditambah"
        captain_msg = (
            f"Ada tambahan kuota {added_str} untuk {ship.name}. "
            f"Sisa kuota sekarang {rem_str}."
        )
    else:
        owner_title = "Kuota kapal diperbarui"
        owner_msg = f"Sisa kuota {ship.name} tahun {quota_obj.year} diperbarui menjadi {rem_str}."
        captain_title = "Kuota kapal diperbarui"
        captain_msg = f"Sisa kuota {ship.name} tahun {quota_obj.year} diperbarui menjadi {rem_str}."

    owner_user = getattr(getattr(ship, "owner", None), "user", None)
    if owner_user:
        create_notification(
            owner_user,
            title=owner_title,
            message=owner_msg,
            category="quota",
            severity="success",
            action_url="/owner/fleet",
            metadata={"ship_id": ship.id, "year": quota_obj.year, "quota_kg": total},
        )

    captain_user = getattr(getattr(ship, "captain", None), "user", None)
    if captain_user:
        create_notification(
            captain_user,
            title=captain_title,
            message=captain_msg,
            category="quota",
            severity="success",
            action_url="/captain/ship",
            metadata={"ship_id": ship.id, "year": quota_obj.year, "quota_kg": total},
        )


def notify_ship_status(ship, created: bool = False, previous_captain_id=None) -> None:
    """Notify captain when assigned to a ship and owner when an active ship has no captain."""
    if ship.captain_id and (created or ship.captain_id != previous_captain_id):
        captain_user = getattr(getattr(ship, "captain", None), "user", None)
        if captain_user:
            create_notification(
                captain_user,
                title="Tugas kapal baru",
                message=f"Anda sekarang ditugaskan sebagai nahkoda untuk kapal {ship.name}.",
                category="fleet",
                severity="info",
                action_url="/captain/ship",
                dedupe_key=f"ship-captain-{ship.id}-{ship.captain_id}",
                dedupe_within_hours=24,
                metadata={"ship_id": ship.id},
            )

    if ship.active and not ship.captain_id and ship.owner_id:
        owner_user = getattr(getattr(ship, "owner", None), "user", None)
        if owner_user:
            create_notification(
                owner_user,
                title="Kapal belum ada nahkoda",
                message=f"{ship.name} belum ada nahkodanya. Pilih nahkoda supaya kapal siap melaut.",
                category="fleet",
                severity="warning",
                action_url="/owner/captains",
                dedupe_key=f"ship-no-captain-{ship.id}",
                dedupe_within_hours=72,
                metadata={"ship_id": ship.id},
            )


def notify_iot_anomaly(scale, warning_message: str) -> None:
    """Notify staff, admin, and regulator when an IoT scale sends an unstable spike."""
    scale_name = getattr(scale, "name", None) or getattr(scale, "device_id", "IoT")
    for user in _get_users_for_roles("superadmin", "admin", "regulator"):
        create_notification(
            user,
            title=f"Timbangan {scale_name} perlu dicek",
            message=warning_message,
            category="iot",
            severity="warning",
            action_url=_get_role_action_url(
                user,
                {
                    "superadmin": "/admin/scales",
                    "admin": "/staff/scales",
                    "regulator": "/regulator/scales",
                },
            ),
            dedupe_key=f"iot-anomaly-{scale.device_id}",
            dedupe_within_hours=1,
            metadata={"device_id": scale.device_id},
        )


def notify_pending_account(registered_user: CustomUser) -> None:
    """Notify SuperAdmins when a newly registered user awaits manual approval."""
    role_key = getattr(registered_user, "role", "owner")
    action_url = "/admin/captains" if role_key == "captain" else "/admin/owners"
    for admin_user in _get_users_for_roles("superadmin"):
        create_notification(
            admin_user,
            title="Akun baru menunggu persetujuan",
            message=f"Akun {registered_user.username} baru mendaftar dan berstatus Diproses untuk aktivasi.",
            category="account",
            severity="info",
            action_url=action_url,
            dedupe_key=f"pending-user-{registered_user.id}",
            metadata={"user_id": registered_user.id, "role": role_key},
        )


def sync_live_alerts_for_user(user: CustomUser) -> None:
    """Ensure existing live warnings (low quota, missing captain, pending IoT, chain mismatch) surface cleanly."""
    if not user or not user.is_authenticated:
        return

    role_key = _resolve_role_key(user)

    if role_key == "owner" and getattr(user, "owner_id", None):
        from ships.models import Quota, Ship

        for ship in Ship.objects.filter(owner_id=user.owner_id, active=True, captain__isnull=True):
            notify_ship_status(ship)

        for quota in Quota.objects.filter(
            ship__owner_id=user.owner_id, is_active=True
        ).select_related("ship", "ship__owner__user", "ship__captain__user"):
            notify_quota_threshold(quota)
        return

    if role_key == "captain" and hasattr(user, "captain") and user.captain:
        from ships.models import Quota

        for quota in Quota.objects.filter(
            ship__captain=user.captain, is_active=True
        ).select_related("ship", "ship__owner__user", "ship__captain__user"):
            notify_quota_threshold(quota)
        return

    if role_key in ("superadmin", "admin", "regulator"):
        from ships.models import Quota

        for quota in Quota.objects.filter(is_active=True).select_related(
            "ship", "ship__owner__user", "ship__captain__user"
        ):
            notify_quota_threshold(quota)

        try:
            from iot_scales.models import ScaleReading

            pending_count = ScaleReading.objects.filter(status="pending").count()
            if pending_count > 0:
                today_key = timezone.localdate().isoformat()
                create_notification(
                    user,
                    title="Ada hasil timbang menunggu disimpan",
                    message=f"{pending_count} data timbangan IoT di dermaga belum disimpan ke laporan tangkapan.",
                    category="iot",
                    severity="info",
                    action_url=_get_role_action_url(
                        user,
                        {
                            "superadmin": "/admin/scales",
                            "admin": "/staff/scales",
                            "regulator": "/regulator/scales",
                        },
                    ),
                    dedupe_key=f"iot-pending-{today_key}",
                    dedupe_within_hours=24,
                    metadata={"pending_count": pending_count},
                )
        except Exception:
            pass

        if role_key in ("superadmin", "regulator"):
            try:
                from blockchain.application.blockchain_service import (
                    BlockchainApplicationService,
                )

                status_data = BlockchainApplicationService().get_status()
                if status_data and status_data.get("valid") is False:
                    block_count = status_data.get("block_count", 0)
                    create_notification(
                        user,
                        title="Data blockchain perlu dicek",
                        message="Ditemukan ketidaksesuaian pada rantai data blok. Perlu segera diperiksa.",
                        category="blockchain",
                        severity="critical",
                        action_url=_get_role_action_url(
                            user,
                            {
                                "superadmin": "/admin/blockchain",
                                "regulator": "/regulator/verify",
                            },
                        ),
                        dedupe_key=f"blockchain-invalid-{block_count}",
                        dedupe_within_hours=24,
                        metadata={"block_count": block_count},
                    )
                elif status_data and status_data.get("valid") is True:
                    Notification.objects.filter(
                        recipient=user,
                        category="blockchain",
                        dedupe_key__startswith="blockchain-invalid-",
                        is_dismissed=False,
                    ).update(is_dismissed=True, is_read=True, read_at=timezone.now())
            except Exception:
                pass
