from django.contrib.auth.backends import ModelBackend
from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Q
from ships.models import Ship

User = get_user_model()

class ShipNumberOrUsernameBackend(ModelBackend):
    """
    Custom authentication backend that allows users to log in with either:
    1. Their username
    2. Their ship registration number (for captains or owners associated with ships)
    """
    
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None or password is None:
            return None
            
        try:
            # First, try to find a user with the provided username (prefetch 1-to-1 profiles in 1 query)
            user = (
                User._default_manager.select_related('owner', 'captain', 'admin_profile')
                .get(username=username)
            )
            if user.check_password(password) and self.user_can_authenticate(user):
                return user
            return None
        except User.DoesNotExist:
            # If not found, check if it's a ship registration number
            try:
                ship = (
                    Ship._default_manager.select_related('owner__user', 'captain__user')
                    .filter(registration_number__iexact=username)
                    .first()
                )
                if not ship:
                    return None
                candidates = []
                if ship.owner and getattr(ship.owner, 'user', None):
                    candidates.append(ship.owner.user)
                if ship.captain and getattr(ship.captain, 'user', None):
                    candidates.append(ship.captain.user)
                for candidate in candidates:
                    if candidate.check_password(password) and self.user_can_authenticate(candidate):
                        return candidate
                return None
            except ObjectDoesNotExist:
                return None
    
    def get_user(self, user_id):
        try:
            return (
                User._default_manager.select_related('owner', 'captain', 'admin_profile')
                .get(pk=user_id)
            )
        except User.DoesNotExist:
            return None