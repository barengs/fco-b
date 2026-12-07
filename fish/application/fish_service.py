"""
Fish Application Service Facade (Application Layer)
Re-exports FishSpeciesApplicationService and FishApplicationService for backward compatibility.
"""

from .fish_catch_service import FishApplicationService
from .fish_species_service import FishSpeciesApplicationService

__all__ = [
    'FishSpeciesApplicationService',
    'FishApplicationService',
]
