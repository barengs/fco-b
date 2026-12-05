"""Shared helpers for Owner & Captain 3-state account lifecycle management."""

import re
from typing import Any, Dict, Optional

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from rest_framework import serializers

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]+$")


ACCOUNT_WRITE_FIELDS = (
    "create_account",
    "account_username",
    "account_password",
    "account_email",
    "account_status",
)


def is_superadmin_user(user) -> bool:
    """Return True if the authenticated user holds Super Admin privileges."""
    if not (user and user.is_authenticated):
        return False
    if user.is_superuser or getattr(user, "role", "") == "superadmin":
        return True
    if hasattr(user, "userrole_set"):
        return user.userrole_set.filter(role__name="superadmin").exists()
    return False


def get_linked_user(instance):
    """Safely fetch linked CustomUser for either Owner (reverse) or Captain (forward)."""
    try:
        return getattr(instance, "user", None)
    except ObjectDoesNotExist:
        return None


def resolve_account_info(instance) -> Dict[str, Any]:
    """Compute unified 3-state account summary for an Owner or Captain instance."""
    linked_user = get_linked_user(instance)
    if linked_user is None:
        return {
            "user_id": None,
            "username": None,
            "has_account": False,
            "is_active": False,
            "is_pending_verification": False,
            "account_status": "inactive",
            "account_status_label": "Nonaktif",
        }

    if linked_user.is_active:
        status_code = "active"
        status_label = "Aktif"
        is_pending = False
    elif getattr(linked_user, "is_pending_verification", False):
        status_code = "pending"
        status_label = "Diproses"
        is_pending = True
    else:
        status_code = "inactive"
        status_label = "Nonaktif"
        is_pending = False

    return {
        "user_id": linked_user.id,
        "username": linked_user.username,
        "has_account": True,
        "is_active": bool(linked_user.is_active),
        "is_pending_verification": is_pending,
        "account_status": status_code,
        "account_status_label": status_label,
    }


def has_account_write_intent(raw_data: Any) -> bool:
    """Detect whether incoming request data attempts to create or change an account."""
    if not isinstance(raw_data, dict):
        return False
    create_flag = raw_data.get("create_account")
    if isinstance(create_flag, str):
        if create_flag.lower() in ("true", "1"):
            return True
    elif bool(create_flag):
        return True

    for field in ("account_username", "account_password", "account_email", "account_status"):
        val = raw_data.get(field)
        if val is not None and str(val).strip() != "":
            return True
    return False


def apply_superadmin_account_changes(
    instance,
    role_type: str,
    account_data: Dict[str, Any],
) -> None:
    """Optionally create login credentials for unlinked records or update email/status on linked users."""
    from owners.models import CustomUser
    from authentication.application.auth_service import send_account_status_email
    from authentication.infrastructure.token_service import TokenService
    from rest_framework.authtoken.models import Token

    linked_user = get_linked_user(instance)
    wants_create = bool(account_data.get("create_account"))
    raw_username = (account_data.get("account_username") or "").strip()
    raw_password = account_data.get("account_password") or ""
    raw_email = (account_data.get("account_email") or "").strip()
    requested_status: Optional[str] = account_data.get("account_status") or None

    with transaction.atomic():
        if linked_user is None:
            if not wants_create and not raw_username and not raw_password:
                if requested_status and requested_status != "inactive":
                    raise serializers.ValidationError(
                        {
                            "account_username": (
                                "Isi username, email, dan kata sandi untuk langsung mengaktifkan akun, "
                                "atau biarkan status Nonaktif agar user mendaftar mandiri."
                            )
                        }
                    )
                return

            if not raw_username:
                raise serializers.ValidationError(
                    {"account_username": "Username akun wajib diisi saat membuat akun login."}
                )
            if len(raw_username) < 3:
                raise serializers.ValidationError(
                    {"account_username": "Username akun minimal 3 karakter."}
                )
            if not USERNAME_RE.match(raw_username):
                raise serializers.ValidationError(
                    {
                        "account_username": (
                            "Username hanya boleh berisi huruf, angka, titik (.), "
                            "tanda hubung (-), atau garis bawah (_)."
                        )
                    }
                )
            if len(raw_password) < 8:
                raise serializers.ValidationError(
                    {"account_password": "Kata sandi akun minimal 8 karakter."}
                )
            if CustomUser.objects.filter(username__iexact=raw_username).exists():
                raise serializers.ValidationError(
                    {"account_username": f"Username '{raw_username}' sudah digunakan."}
                )

            resolved_email = raw_email or (getattr(instance, "email", None) or "").strip()
            if not resolved_email:
                raise serializers.ValidationError(
                    {"account_email": "Alamat email aktif wajib diisi saat membuat akun login."}
                )

            if raw_email and (getattr(instance, "email", None) or "").strip() != raw_email:
                instance.email = raw_email
                instance.save(update_fields=["email"])

            is_active_flag = requested_status != "inactive"

            user = CustomUser.objects.create_user(
                username=raw_username,
                email=resolved_email,
                password=raw_password,
                role=role_type,
            )
            user.is_active = is_active_flag
            user.is_pending_verification = False

            if role_type == "owner":
                user.owner = instance
                user.save()
                instance.user = user
            else:
                user.save()
                instance.user = user
                instance.save(update_fields=["user"])
            return

        if raw_email and (getattr(instance, "email", None) or "").strip() != raw_email:
            instance.email = raw_email
            instance.save(update_fields=["email"])

        resolved_email = raw_email or (getattr(instance, "email", None) or "").strip()
        user_update_fields = []
        if resolved_email and (linked_user.email or "").strip() != resolved_email:
            linked_user.email = resolved_email
            user_update_fields.append("email")

        status_changed = False
        next_active = bool(linked_user.is_active)
        if requested_status is not None:
            prev_active = bool(linked_user.is_active)
            prev_pending = bool(getattr(linked_user, "is_pending_verification", False))

            if requested_status == "active":
                next_active = True
                next_pending = False
            elif requested_status == "pending":
                next_active = False
                next_pending = True
            else:
                next_active = False
                next_pending = False

            if prev_active != next_active or prev_pending != next_pending:
                linked_user.is_active = next_active
                linked_user.is_pending_verification = next_pending
                user_update_fields.extend(["is_active", "is_pending_verification"])
                status_changed = True

        if user_update_fields:
            linked_user.save(update_fields=user_update_fields)

        if status_changed and not next_active:
            Token.objects.filter(user=linked_user).delete()
            TokenService.revoke_all_user_tokens(linked_user)

        recipient_email = (linked_user.email or getattr(instance, "email", None) or "").strip()
        if status_changed and recipient_email and requested_status in ("active", "inactive"):
            send_account_status_email(
                recipient_email=recipient_email,
                username=linked_user.username,
                is_active=next_active,
            )


def set_linked_account_status(
    instance,
    *,
    is_active: bool,
    reason: str = "",
) -> Dict[str, Any]:
    """Activate or deactivate the CustomUser linked to an Owner or Captain."""
    from authentication.application.auth_service import send_account_status_email
    from authentication.infrastructure.token_service import TokenService
    from rest_framework.authtoken.models import Token

    linked_user = get_linked_user(instance)
    if linked_user is None:
        raise serializers.ValidationError(
            {
                "error": (
                    "Data ini belum memiliki akun login. Aktifkan dengan membuatkan akun terlebih dahulu "
                    "atau tunggu pemilik/nahkoda mendaftar melalui halaman registrasi."
                )
            }
        )

    with transaction.atomic():
        linked_user.is_active = is_active
        linked_user.is_pending_verification = False
        linked_user.save(update_fields=["is_active", "is_pending_verification"])

        if not is_active:
            Token.objects.filter(user=linked_user).delete()
            TokenService.revoke_all_user_tokens(linked_user)

    recipient_email = (linked_user.email or getattr(instance, "email", None) or "").strip()
    email_sent = False
    if recipient_email:
        email_sent = send_account_status_email(
            recipient_email=recipient_email,
            username=linked_user.username,
            is_active=is_active,
            reason=reason,
        )

    status_label = "diaktifkan" if is_active else "dinonaktifkan"
    return {
        "message": f"Akun {linked_user.username} berhasil {status_label}.",
        "email_sent": email_sent,
        "linked_user": linked_user,
    }
