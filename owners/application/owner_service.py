"""
Owner Application Service (Application Layer)
Orchestrates business logic for vessel owners and captains.
"""

import logging
from typing import Optional, List, Dict, Any
from django.apps import apps
from django.db.models import Q

from ..domain.owner_domain import OwnerDomain, OwnerDomainService

logger = logging.getLogger(__name__)


class OwnerApplicationService:
    """
    Application service for vessel owners and captains.
    """

    def __init__(self):
        self._model = None
        self._captain_model = None

    @property
    def model(self):
        if self._model is None:
            self._model = self._get_model("owners", "Owner")
        return self._model

    @property
    def captain_model(self):
        if self._captain_model is None:
            self._captain_model = self._get_model("owners", "Captain")
        return self._captain_model

    def _get_model(self, app_label: str, model_name: str):
        return apps.get_model(app_label, model_name)

    def get_owners_queryset(
        self,
        search: Optional[str] = None,
        account_status: Optional[str] = None,
    ):
        """Get queryset for owners with select_related/prefetch and optional filters."""
        qs = (
            self.model.objects.exclude(full_name__startswith='Owner of ')
            .select_related('user')
            .prefetch_related('ships', 'captains')
            .order_by('-id')
        )
        if search:
            qs = qs.filter(
                Q(full_name__icontains=search)
                | Q(email__icontains=search)
                | Q(phone__icontains=search)
                | Q(user__username__icontains=search)
            )
        if account_status == 'active':
            qs = qs.filter(user__isnull=False, user__is_active=True)
        elif account_status == 'pending':
            qs = qs.filter(
                user__isnull=False,
                user__is_active=False,
                user__is_pending_verification=True,
            )
        elif account_status == 'inactive':
            qs = qs.filter(
                Q(user__isnull=True)
                | Q(user__is_active=False, user__is_pending_verification=False)
            )
        return qs

    def get_captains_queryset(
        self,
        user=None,
        owner_id=None,
        search: Optional[str] = None,
        account_status: Optional[str] = None,
    ):
        """Get queryset for captains with role-based and search filtering."""
        qs = (
            self.captain_model.objects.select_related('owner', 'user')
            .prefetch_related('ships')
            .order_by('-id')
        )

        if user and getattr(user, 'role', '') == 'owner':
            owner_obj = getattr(user, 'owner', None)
            if owner_obj:
                qs = qs.filter(
                    Q(owner=owner_obj) | Q(ships__owner=owner_obj)
                ).distinct()
            elif owner_id:
                qs = qs.filter(
                    Q(owner_id=owner_id) | Q(ships__owner_id=owner_id)
                ).distinct()
        elif owner_id:
            qs = qs.filter(
                Q(owner_id=owner_id) | Q(ships__owner_id=owner_id)
            ).distinct()

        if search:
            qs = qs.filter(
                Q(full_name__icontains=search)
                | Q(license_number__icontains=search)
                | Q(email__icontains=search)
                | Q(user__username__icontains=search)
            )
        if account_status == 'active':
            qs = qs.filter(user__isnull=False, user__is_active=True)
        elif account_status == 'pending':
            qs = qs.filter(
                user__isnull=False,
                user__is_active=False,
                user__is_pending_verification=True,
            )
        elif account_status == 'inactive':
            qs = qs.filter(
                Q(user__isnull=True)
                | Q(user__is_active=False, user__is_pending_verification=False)
            )
        return qs

    def get_all_owners(self) -> List[dict]:
        """Get all vessel owners."""
        owners = self.model.objects.all().order_by("full_name")
        return [self._to_dict(o) for o in owners]

    def get_owner_by_id(self, owner_id: int) -> Optional[dict]:
        """Get an owner by ID."""
        try:
            owner = self.model.objects.get(id=owner_id)
            return self._to_dict(owner)
        except self.model.DoesNotExist:
            return None

    def create_owner(self, full_name: str, email: str,
                    phone: str = "", address: str = "",
                    owner_type: str = "individual") -> dict:
        """
        Create a new owner with validation.
        """
        validation = OwnerDomainService.validate_owner_data(
            full_name=full_name,
            email=email,
            phone=phone,
            address=address,
            owner_type=owner_type
        )

        if not validation["is_valid"]:
            return {
                "success": False,
                "errors": validation["errors"]
            }

        formatted = OwnerDomainService.format_owner_data(
            full_name=full_name,
            email=email,
            phone=phone,
            address=address,
            owner_type=owner_type
        )

        if self.model.objects.filter(email=formatted["email"]).exists():
            return {
                "success": False,
                "errors": [f"Email '{formatted['email']}' sudah terdaftar."]
            }

        try:
            owner = self.model.objects.create(
                full_name=formatted['full_name'],
                email=formatted['email'],
                phone=formatted['phone'],
                address=formatted['address'],
                owner_type=formatted['owner_type']
            )
            return {
                'success': True,
                'data': self._to_dict(owner)
            }
        except Exception:
            logger.exception("Gagal menyimpan data pemilik %s", formatted['email'])
            return {
                'success': False,
                'errors': ['Gagal menyimpan data pemilik kapal.']
            }

    def _to_dict(self, owner) -> dict:
        """Convert model instance to dictionary."""
        return {
            'id': owner.id,
            'full_name': owner.full_name,
            'email': owner.email,
            'phone': owner.phone,
            'address': owner.address,
            'owner_type': owner.owner_type,
            'is_active': owner.is_active,
        }
