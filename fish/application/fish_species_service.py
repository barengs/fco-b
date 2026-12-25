"""
Fish Species Application Service (Application Layer)
Orchestrates business logic for fish species catalog management.
"""

import csv
import logging
from io import StringIO
from typing import List, Optional

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import transaction

from ..domain.fish_domain import FishSpeciesDomainService

logger = logging.getLogger(__name__)


class FishSpeciesApplicationService:
    """
    Application service for fish species management.
    """

    def __init__(self):
        self._model = None

    @property
    def model(self):
        if self._model is None:
            self._model = self._get_model('fish', 'FishSpecies')
        return self._model

    def _get_model(self, app_label: str, model_name: str):
        return apps.get_model(app_label, model_name)

    def get_all_species(self) -> List[dict]:
        """Get all fish species."""
        species = self.model.objects.all().order_by('name')
        return [self._to_dict(s) for s in species]

    def get_species_by_id(self, species_id: int) -> Optional[dict]:
        """Get a fish species by ID."""
        try:
            species = self.model.objects.get(id=species_id)
            return self._to_dict(species)
        except self.model.DoesNotExist:
            return None

    def create_species(
        self,
        name: str,
        scientific_name: str = '',
        description: str = '',
    ) -> dict:
        """
        Create a new fish species with validation.
        """
        validation = FishSpeciesDomainService.validate_species_data(
            name=name,
            scientific_name=scientific_name,
            description=description,
        )

        if not validation.is_valid:
            return {
                'success': False,
                'errors': validation.errors,
            }

        formatted = FishSpeciesDomainService.format_species_data(
            name=name,
            scientific_name=scientific_name,
            description=description,
        )

        if self.model.objects.filter(name=formatted['name']).exists():
            return {
                'success': False,
                'errors': [f"Spesies ikan '{formatted['name']}' sudah terdaftar."],
            }

        try:
            species = self.model.objects.create(
                name=formatted['name'],
                scientific_name=formatted['scientific_name'],
                description=formatted['description'],
            )
            return {
                'success': True,
                'data': self._to_dict(species),
            }
        except Exception:
            logger.exception("Gagal menyimpan spesies ikan %s", formatted['name'])
            return {
                'success': False,
                'errors': ['Gagal menyimpan data spesies ikan.'],
            }

    def update_species(
        self,
        species_id: int,
        name: str = None,
        scientific_name: str = None,
        description: str = None,
    ) -> dict:
        """
        Update an existing fish species.
        """
        try:
            species = self.model.objects.get(id=species_id)
        except self.model.DoesNotExist:
            return {
                'success': False,
                'errors': ['Spesies ikan tidak ditemukan.'],
            }

        new_name = name if name is not None else species.name
        new_scientific = (
            scientific_name if scientific_name is not None else species.scientific_name
        )
        new_description = (
            description if description is not None else species.description
        )

        validation = FishSpeciesDomainService.validate_species_data(
            name=new_name,
            scientific_name=new_scientific,
            description=new_description,
        )

        if not validation.is_valid:
            return {
                'success': False,
                'errors': validation.errors,
            }

        formatted = FishSpeciesDomainService.format_species_data(
            name=new_name,
            scientific_name=new_scientific,
            description=new_description,
        )

        if (
            self.model.objects.filter(name=formatted['name'])
            .exclude(id=species_id)
            .exists()
        ):
            return {
                'success': False,
                'errors': [f"Nama ikan '{formatted['name']}' sudah dipakai."],
            }

        try:
            species.name = formatted['name']
            species.scientific_name = formatted['scientific_name']
            species.description = formatted['description']
            species.save()
            return {
                'success': True,
                'data': self._to_dict(species),
            }
        except Exception:
            logger.exception("Gagal memperbarui spesies ikan ID %s", species_id)
            return {
                'success': False,
                'errors': ['Gagal memperbarui data spesies ikan.'],
            }

    def delete_species(self, species_id: int) -> dict:
        """Delete a fish species by ID."""
        try:
            species = self.model.objects.get(id=species_id)
            species_name = species.name
            species.delete()
            return {
                'success': True,
                'message': f'Spesies ikan "{species_name}" berhasil dihapus.',
            }
        except self.model.DoesNotExist:
            return {
                'success': False,
                'errors': ['Spesies ikan tidak ditemukan.'],
            }

    def import_species_from_csv(
        self,
        csv_data,
        clear_existing: bool = False,
        user=None,
    ) -> dict:
        """Import fish species from CSV string or file content."""
        if clear_existing:
            CatchDetail = self._get_model('catches', 'CatchDetail')
            if CatchDetail.objects.exists():
                return {
                    'error': 'Tidak dapat menghapus seluruh spesies (clear_existing) karena masih terdapat riwayat tangkapan yang terhubung.'
                }

        try:
            if hasattr(csv_data, 'read'):
                csv_string = csv_data.read().decode('utf-8')
            elif isinstance(csv_data, bytes):
                csv_string = csv_data.decode('utf-8')
            else:
                csv_string = str(csv_data)

            reader = csv.DictReader(StringIO(csv_string))
            if not reader.fieldnames or 'name' not in reader.fieldnames:
                return {'error': 'Format CSV spesies harus menyertakan kolom header "name".'}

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
                        name = row.get('name', '').strip()
                        scientific_name = row.get('scientific_name', '').strip() or None
                        description = row.get('description', '').strip() or None

                        if not name:
                            error_details.append(f'Baris {row_num}: Nama ikan wajib diisi.')
                            error_count += 1
                            continue

                        species, created = self.model.objects.get_or_create(
                            name=name,
                            defaults={
                                'scientific_name': scientific_name,
                                'description': description,
                            },
                        )

                        if created:
                            created_count += 1
                        else:
                            updated = False
                            if scientific_name and species.scientific_name != scientific_name:
                                species.scientific_name = scientific_name
                                updated = True
                            if description and species.description != description:
                                species.description = description
                                updated = True
                            if updated:
                                species.save()
                                updated_count += 1

                    except ValidationError as ve:
                        logger.warning("Validasi spesies baris %s gagal: %s", row_num, ve)
                        error_details.append(
                            f'Baris {row_num}: Data spesies tidak valid.'
                        )
                        error_count += 1
                    except Exception:
                        logger.exception("Gagal memproses spesies baris %s", row_num)
                        error_details.append(
                            f'Baris {row_num}: Data baris gagal diproses.'
                        )
                        error_count += 1

            return {
                'message': 'Data spesies berhasil diimpor.',
                'created': created_count,
                'updated': updated_count,
                'errors': error_count,
                'error_details': error_details if error_details else None,
            }
        except Exception:
            logger.exception("Gagal mengimpor CSV spesies ikan")
            return {'error': 'Gagal mengimpor file CSV spesies ikan.'}

    def get_template_csv(self) -> str:
        """Generate CSV template for fish species."""
        output = StringIO()
        writer = csv.writer(output)
        writer.writerow(['name', 'scientific_name', 'description'])
        writer.writerow([
            'Ikan Lele',
            'Clarias batrachus',
            'Ikan air tawar yang populer di Indonesia',
        ])
        return output.getvalue()

    def get_fish_template_csv(self) -> str:
        """Generate CSV template for individual fish."""
        output = StringIO()
        writer = csv.writer(output)
        writer.writerow(['nama_jenis', 'nama_ikan', 'berat_kg', 'catatan'])
        writer.writerow([
            'Ikan Lele',
            'Lele Super',
            '1.2',
            'Ikan berkualitas tinggi',
        ])
        return output.getvalue()

    def _to_dict(self, species) -> dict:
        """Convert model instance to dictionary."""
        return {
            'id': species.id,
            'name': species.name,
            'scientific_name': species.scientific_name,
            'description': species.description,
        }
