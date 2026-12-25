"""
Fish Catch Application Service (Application Layer)
Orchestrates business logic for individual fish sample and catch records.
"""

import csv
import logging
from decimal import Decimal, InvalidOperation
from io import StringIO
from typing import List, Optional

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import transaction

from ..domain.fish_domain import FishDomainService

logger = logging.getLogger(__name__)


class FishApplicationService:
    """
    Application service for fish catch records.
    """

    def __init__(self):
        self._model = None

    @property
    def model(self):
        if self._model is None:
            self._model = self._get_model('fish', 'Fish')
        return self._model

    def _get_model(self, app_label: str, model_name: str):
        return apps.get_model(app_label, model_name)

    def get_all_catches(self) -> List[dict]:
        """Get all fish catch records."""
        catches = self.model.objects.all().order_by('-catch_date')
        return [self._to_dict(c) for c in catches]

    def get_catch_by_id(self, catch_id: int) -> Optional[dict]:
        """Get a catch record by ID."""
        try:
            catch = self.model.objects.get(id=catch_id)
            return self._to_dict(catch)
        except self.model.DoesNotExist:
            return None

    def create_catch(
        self,
        fish_species: str,
        weight_kg: float,
        location: str = '',
        notes: str = '',
        ship_registration: str = '',
    ) -> dict:
        """
        Create a new catch record with validation.
        """
        validation = FishDomainService.validate_fish_data(
            fish_species=fish_species,
            weight_kg=weight_kg,
            location=location,
            notes=notes,
        )

        if not validation.is_valid:
            return {
                'success': False,
                'errors': validation.errors,
            }

        formatted = FishDomainService.format_fish_data(
            fish_species=fish_species,
            weight_kg=weight_kg,
            location=location,
            notes=notes,
        )

        try:
            catch = self.model.objects.create(
                fish_species=formatted['fish_species'],
                weight_kg=formatted['weight_kg'],
                location=formatted['location'],
                notes=formatted['notes'],
                ship_registration=ship_registration,
            )
            return {
                'success': True,
                'data': self._to_dict(catch),
            }
        except Exception:
            logger.exception("Gagal menyimpan laporan tangkapan")
            return {
                'success': False,
                'errors': ['Gagal menyimpan laporan tangkapan.'],
            }

    def update_catch(
        self,
        catch_id: int,
        fish_species: str = None,
        weight_kg: float = None,
        location: str = None,
        notes: str = None,
    ) -> dict:
        """
        Update an existing catch record.
        """
        try:
            catch = self.model.objects.get(id=catch_id)
        except self.model.DoesNotExist:
            return {
                'success': False,
                'errors': ['Laporan tangkapan tidak ditemukan.'],
            }

        new_species = fish_species if fish_species is not None else catch.fish_species
        new_weight = weight_kg if weight_kg is not None else catch.weight_kg
        new_location = location if location is not None else catch.location
        new_notes = notes if notes is not None else catch.notes

        validation = FishDomainService.validate_fish_data(
            fish_species=new_species,
            weight_kg=new_weight,
            location=new_location,
            notes=new_notes,
        )

        if not validation.is_valid:
            return {
                'success': False,
                'errors': validation.errors,
            }

        try:
            catch.fish_species = new_species
            catch.weight_kg = new_weight
            catch.location = new_location
            catch.notes = new_notes
            catch.save()
            return {
                'success': True,
                'data': self._to_dict(catch),
            }
        except Exception:
            logger.exception("Gagal memperbarui laporan tangkapan ID %s", catch_id)
            return {
                'success': False,
                'errors': ['Gagal memperbarui laporan tangkapan.'],
            }

    def delete_catch(self, catch_id: int) -> dict:
        """Delete a catch record by ID."""
        try:
            catch = self.model.objects.get(id=catch_id)
            species = catch.fish_species
            weight = catch.weight_kg
            catch.delete()
            return {
                'success': True,
                'message': f'Laporan tangkapan {species} ({weight} kg) berhasil dihapus.',
            }
        except self.model.DoesNotExist:
            return {
                'success': False,
                'errors': ['Laporan tangkapan tidak ditemukan.'],
            }

    def import_catches_from_csv(
        self,
        csv_data,
        clear_existing: bool = False,
        user=None,
    ) -> dict:
        """Import individual fish catches from CSV string or file content."""
        FishSpecies = self._get_model('fish', 'FishSpecies')

        try:
            if hasattr(csv_data, 'read'):
                csv_string = csv_data.read().decode('utf-8')
            elif isinstance(csv_data, bytes):
                csv_string = csv_data.decode('utf-8')
            else:
                csv_string = str(csv_data)

            reader = csv.DictReader(StringIO(csv_string))
            if not reader.fieldnames or 'nama_jenis' not in reader.fieldnames:
                return {'error': 'Format CSV sampel ikan harus menyertakan kolom header "nama_jenis".'}

            rows = list(reader)
            created_count = 0
            updated_count = 0
            error_count = 0
            error_details = []

            with transaction.atomic():
                if clear_existing:
                    self.model.objects.all().delete()

                for row_num, row in enumerate(rows, start=1):
                    try:
                        species_name = row.get('nama_jenis', '').strip()
                        name = row.get('nama_ikan', '').strip() or None
                        weight = row.get('berat_kg', '').strip()
                        notes = row.get('catatan', '').strip() or None

                        if not species_name:
                            error_details.append(
                                f'Baris {row_num}: Nama jenis ikan wajib diisi.'
                            )
                            error_count += 1
                            continue

                        try:
                            species = FishSpecies.objects.get(name=species_name)
                        except FishSpecies.DoesNotExist:
                            error_details.append(
                                f'Baris {row_num}: Jenis ikan "{species_name}" tidak ditemukan.'
                            )
                            error_count += 1
                            continue

                        weight_decimal = None
                        if weight:
                            try:
                                weight_decimal = Decimal(weight)
                            except (ValueError, InvalidOperation):
                                error_details.append(
                                    f'Baris {row_num}: Nilai berat "{weight}" tidak valid.'
                                )
                                error_count += 1
                                continue

                        fish = self.model(
                            species=species,
                            name=name,
                            weight=weight_decimal,
                            notes=notes,
                        )
                        fish.full_clean()
                        fish.save()
                        created_count += 1

                    except ValidationError as ve:
                        logger.warning(
                            "Validasi sampel ikan baris %s gagal: %s", row_num, ve
                        )
                        error_details.append(
                            f'Baris {row_num}: Data sampel ikan tidak valid.'
                        )
                        error_count += 1
                    except Exception:
                        logger.exception("Gagal memproses sampel ikan baris %s", row_num)
                        error_details.append(
                            f'Baris {row_num}: Data baris gagal diproses.'
                        )
                        error_count += 1

            return {
                'message': 'Data sampel ikan berhasil diimpor.',
                'created': created_count,
                'updated': updated_count,
                'errors': error_count,
                'error_details': error_details if error_details else None,
            }
        except Exception:
            logger.exception("Gagal mengimpor CSV sampel ikan")
            return {'error': 'Gagal mengimpor file CSV sampel ikan.'}

    def _to_dict(self, catch) -> dict:
        """Convert model instance to dictionary."""
        return {
            'id': catch.id,
            'fish_species': catch.fish_species,
            'weight_kg': catch.weight_kg,
            'location': catch.location,
            'notes': catch.notes,
            'ship_registration': catch.ship_registration,
            'catch_date': catch.catch_date.isoformat() if catch.catch_date else None,
        }
