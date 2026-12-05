from django.db import transaction
from rest_framework import serializers

from .models import Captain, Owner
from .application.account_status_service import (
    ACCOUNT_WRITE_FIELDS,
    apply_superadmin_account_changes,
    get_linked_user,
    resolve_account_info,
)


class AccountLinkedSerializerMixin(serializers.ModelSerializer):
    """Shared account lifecycle fields & SuperAdmin creation/status hooks."""

    account_role: str = "owner"

    create_account = serializers.BooleanField(required=False, default=False, write_only=True)
    account_username = serializers.CharField(required=False, allow_blank=True, write_only=True)
    account_password = serializers.CharField(required=False, allow_blank=True, write_only=True)
    account_email = serializers.EmailField(required=False, allow_blank=True, write_only=True)
    account_status = serializers.ChoiceField(
        choices=[("active", "Aktif"), ("inactive", "Nonaktif"), ("pending", "Diproses")],
        required=False,
        write_only=True,
    )

    def _pop_account_data(self, validated_data):
        account_data = {}
        for field in ACCOUNT_WRITE_FIELDS:
            if field in validated_data:
                account_data[field] = validated_data.pop(field)
        return account_data

    def create(self, validated_data):
        account_data = self._pop_account_data(validated_data)
        with transaction.atomic():
            instance = super().create(validated_data)
            if account_data:
                apply_superadmin_account_changes(instance, self.account_role, account_data)
        return instance

    def update(self, instance, validated_data):
        account_data = self._pop_account_data(validated_data)
        with transaction.atomic():
            instance = super().update(instance, validated_data)
            if account_data:
                apply_superadmin_account_changes(instance, self.account_role, account_data)
            else:
                linked_user = get_linked_user(instance)
                profile_email = (getattr(instance, "email", None) or "").strip()
                if linked_user and profile_email and (linked_user.email or "").strip() != profile_email:
                    linked_user.email = profile_email
                    linked_user.save(update_fields=["email"])
        return instance

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data.update(resolve_account_info(instance))
        return data


class OwnerSerializer(AccountLinkedSerializerMixin):
    """Serializer for Owner with related ships, captains, and linked account info."""

    account_role = "owner"

    ships = serializers.SerializerMethodField()
    captains = serializers.SerializerMethodField()

    class Meta:
        model = Owner
        fields = "__all__"

    def get_ships(self, obj):
        """Get ships associated with this owner."""
        ships = obj.ships.all()
        return [
            {
                "id": ship.id,
                "name": ship.name,
                "registration_number": ship.registration_number,
                "active": ship.active,
            }
            for ship in ships
        ]

    def get_captains(self, obj):
        """Get captains associated with this owner."""
        captains = obj.captains.all()
        return [
            {
                "id": captain.id,
                "name": captain.full_name,
                "license_number": captain.license_number,
            }
            for captain in captains
        ]


class CaptainSerializer(AccountLinkedSerializerMixin):
    """Serializer for Captain with related ships, owner, and linked account info."""

    account_role = "captain"

    ships = serializers.SerializerMethodField()
    owner_name = serializers.ReadOnlyField(source="owner.full_name")

    class Meta:
        model = Captain
        fields = "__all__"
        read_only_fields = ("user",)

    def get_ships(self, obj):
        """Get ships operated by this captain."""
        ships = obj.ships.all()
        return [
            {
                "id": ship.id,
                "name": ship.name,
                "registration_number": ship.registration_number,
                "active": ship.active,
            }
            for ship in ships
        ]
