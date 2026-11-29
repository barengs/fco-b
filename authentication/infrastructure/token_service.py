"""
Token Service (Authentication Infrastructure Layer)
Handles token generation and management for authentication.
"""

import uuid
from datetime import datetime, timedelta
from django.utils import timezone
from rest_framework.authtoken.models import Token

from ..domain.user_role import UserRole


class TokenService:
    """
    Service for managing authentication tokens.
    Handles token generation, revocation, and lifecycle management.
    """

    def generate_token(self, user, expires_at=None, remember_me: bool = True) -> object:
        """
        Generate a refresh token for a user.
        When remember_me is True, token expires in 30 days; otherwise 1 day.
        """
        from ..models import RefreshToken
        if expires_at is None:
            days = 30 if remember_me else 1
            expires_at = timezone.now() + timedelta(days=days)
        return RefreshToken.generate_token(user, expires_at)

    @classmethod
    def revoke_all_user_tokens(cls, user) -> bool:
        """
        Revoke all refresh tokens for a user.
        """
        from ..models import RefreshToken
        RefreshToken.objects.filter(user=user, is_revoked=False).update(is_revoked=True)
        return True

    def get_user_token(self, user) -> str:
        """
        Get or create authentication token for user.
        """
        from rest_framework.authtoken.models import Token
        token, created = Token.objects.get_or_create(user=user)
        return token.key
