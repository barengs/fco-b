"""
Catch CSV Service (Application Layer)
Handles bulk CSV validation, dry-run preview, auto-provisioning, and template generation.
"""

import csv
import io
import logging
from django.db import transaction
from django.http import HttpResponse

from ..serializers import FishCatchWithDetailsSerializer

logger = logging.getLogger(__name__)


class CatchCsvValidationError(ValueError):
    """Raised when uploaded CSV input fails validation or decoding."""


class CatchCsvImportService:
    """Use case service for catch CSV template generation and bulk CSV data ingestion."""

    MAX_UPLOAD_SIZE = 10 * 1024 * 1024

    @classmethod
    def generate_template(cls) -> HttpResponse:
        """Download CSV template for catch data import."""
        template_data = [
            [
                'ship_registration', 'ship_name', 'owner_name', 'captain_name',
                'captain_license', 'quota_amount', 'catch_date', 'catch_type',
                'location_latitude', 'location_longitude', 'description',
                'fish_species_name', 'quantity', 'unit', 'value', 'notes', 'wpp_name',
            ],
            [
                'ABC123', 'Kapal Maju Jaya', 'Ahmad Surya', 'Nahkoda Rahman',
                'LSN123456', '50000', '2024-01-15', 'pelagic', '-6.2088',
                '106.8456', 'Tangkapan pagi hari', 'Tuna Sirip Kuning', '150.50',
                'kg', '750000', 'Catch bagus', 'WPP 711',
            ],
            [
                'ABC123', 'Kapal Maju Jaya', 'Ahmad Surya', 'Nahkoda Rahman',
                'LSN123456', '50000', '2024-01-15', 'pelagic', '-6.2088',
                '106.8456', 'Tangkapan pagi hari', 'Ikan Kakap', '75.25',
                'kg', '375000', 'Catch sedang', 'WPP 711',
            ],
            [
                'DEF456', 'Kapal Bahari', 'PT. Samudra Jaya', 'Kapten Budi',
                'LSN789012', '75000', '2024-01-16', 'demersal', '-7.7956',
                '110.3695', 'Tangkapan sore', 'Ikan Kerapu', '45.00',
                'kg', '225000', '', 'WPP 712',
            ],
        ]

        output = io.StringIO()
        writer = csv.writer(output)
        for row in template_data:
            writer.writerow(row)

        csv_content = output.getvalue()
        output.close()

        response = HttpResponse(csv_content, content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="catch_data_import_template.csv"'
        return response

    @classmethod
    def parse_and_import(cls, csv_data=None, csv_file=None, dry_run=False) -> dict:
        """Parse and import catch data from CSV content or uploaded file."""
        if isinstance(dry_run, str):
            dry_run = dry_run.lower() in ('true', '1', 'yes', 'on')

        if csv_data and hasattr(csv_data, 'read'):
            try:
                csv_data = csv_data.read().decode('utf-8')
            except UnicodeDecodeError as exc:
                raise CatchCsvValidationError(
                    'Pastikan format file CSV menggunakan encoding UTF-8.'
                ) from exc

        if csv_file:
            if getattr(csv_file, 'size', 0) > cls.MAX_UPLOAD_SIZE:
                raise CatchCsvValidationError('Ukuran file CSV maksimal 10 MB ya.')
            try:
                csv_data = csv_file.read().decode('utf-8')
            except UnicodeDecodeError as exc:
                raise CatchCsvValidationError(
                    'Pastikan format file CSV menggunakan encoding UTF-8.'
                ) from exc

        if not csv_data:
            raise CatchCsvValidationError('Silakan pilih atau unggah file CSV terlebih dahulu.')

        catch_groups = cls._group_csv_rows(csv_data)

        success_count = 0
        error_count = 0
        results = []

        for catch_key, catch_data in catch_groups.items():
            try:
                with transaction.atomic():
                    ship = cls._get_or_create_ship_api(catch_data, dry_run)

                    if not dry_run:
                        year = int(catch_data['catch_date'].split('-')[0])
                        cls._get_or_create_quota_api(ship, year, catch_data.get('quota_amount'))

                    try:
                        validated_data = cls._validate_catch_data_api(catch_data, ship, dry_run)
                    except Exception as ve:
                        logger.warning("Data baris CSV tangkapan tidak valid: %s", ve)
                        results.append({
                            'status': 'error',
                            'message': 'Data baris tangkapan tidak valid. Periksa format tanggal, jumlah, dan koordinat.',
                        })
                        error_count += 1
                        continue

                    if dry_run:
                        results.append({
                            'status': 'would_import',
                            'message': (
                                f'Pratinjau impor: Kapal {catch_data["ship_registration"]} '
                                f'({catch_data["catch_date"]}) - {len(catch_data["catch_details"])} jenis ikan'
                            ),
                        })
                    else:
                        serializer = FishCatchWithDetailsSerializer(data=validated_data)
                        if serializer.is_valid():
                            serializer.save()
                            success_count += 1
                            results.append({
                                'status': 'success',
                                'message': (
                                    f'Berhasil diimpor: Kapal {catch_data["ship_registration"]} '
                                    f'({catch_data["catch_date"]})'
                                ),
                            })
                        else:
                            results.append({
                                'status': 'error',
                                'message': f'Validasi gagal: {serializer.errors}',
                            })
                            error_count += 1

            except Exception:
                logger.exception("Gagal mengimpor data tangkapan %s", catch_key)
                results.append({
                    'status': 'error',
                    'message': (
                        f'Gagal mengimpor tangkapan kapal {catch_data["ship_registration"]} '
                        f'({catch_data["catch_date"]}).'
                    ),
                })
                error_count += 1

        return {
            'total_processed': len(catch_groups),
            'success_count': success_count,
            'error_count': error_count,
            'dry_run': dry_run,
            'results': results,
        }

    @staticmethod
    def _group_csv_rows(csv_data: str) -> dict:
        try:
            csv_reader = csv.DictReader(io.StringIO(csv_data))
            catch_groups = {}

            for _row_num, row in enumerate(csv_reader, start=2):
                catch_key = (
                    row.get('ship_registration', '').strip(),
                    row.get('catch_date', '').strip(),
                    row.get('catch_type', '').strip(),
                    row.get('location_latitude', '').strip(),
                    row.get('location_longitude', '').strip(),
                    row.get('description', '').strip() or '',
                )

                if catch_key not in catch_groups:
                    catch_groups[catch_key] = {
                        'ship_registration': catch_key[0],
                        'ship_name': row.get('ship_name', '').strip(),
                        'owner_name': row.get('owner_name', '').strip(),
                        'captain_name': row.get('captain_name', '').strip(),
                        'captain_license': row.get('captain_license', '').strip(),
                        'quota_amount': row.get('quota_amount', '').strip(),
                        'catch_date': catch_key[1],
                        'catch_type': catch_key[2],
                        'location_latitude': catch_key[3],
                        'location_longitude': catch_key[4],
                        'description': catch_key[5],
                        'catch_details': [],
                    }

                detail = {
                    'fish_species_name': row.get('fish_species_name', '').strip(),
                    'quantity': row.get('quantity', '').strip(),
                    'unit': row.get('unit', 'kg').strip(),
                    'value': row.get('value', '').strip() or None,
                    'notes': row.get('notes', '').strip() or None,
                    'wpp_id': (row.get('wpp_id') or row.get('wpp') or '').strip() or None,
                    'wpp_code': (row.get('wpp_code') or '').strip() or None,
                    'wpp_name': row.get('wpp_name', '').strip() or None,
                }
                catch_groups[catch_key]['catch_details'].append(detail)

            return catch_groups
        except Exception as exc:
            logger.exception("Gagal membaca data CSV laporan tangkapan")
            raise CatchCsvValidationError(
                'Gagal membaca file CSV. Silakan periksa kembali format kolom dan barisnya.'
            ) from exc

    @classmethod
    def _get_or_create_ship_api(cls, catch_data, dry_run=False):
        from ships.models import Ship

        ship_registration = catch_data['ship_registration']
        try:
            return Ship.objects.get(registration_number=ship_registration)
        except Ship.DoesNotExist:
            pass

        owner = cls._get_or_create_owner_api(catch_data['owner_name'], dry_run)
        captain = cls._get_or_create_captain_api(
            catch_data['captain_name'],
            catch_data['captain_license'],
            owner,
            dry_run,
        )

        if not dry_run:
            return Ship.objects.create(
                name=catch_data['ship_name'],
                registration_number=ship_registration,
                owner=owner,
                captain=captain,
            )
        return Ship(
            name=catch_data['ship_name'],
            registration_number=ship_registration,
            owner=owner,
            captain=captain,
        )

    @staticmethod
    def _get_or_create_owner_api(owner_name, dry_run=False):
        from owners.models import Owner

        try:
            return Owner.objects.get(full_name=owner_name)
        except Owner.DoesNotExist:
            if not dry_run:
                return Owner.objects.create(
                    full_name=owner_name,
                    owner_type='individual',
                )
            return Owner(full_name=owner_name, owner_type='individual')

    @staticmethod
    def _get_or_create_captain_api(captain_name, license_number, owner, dry_run=False):
        from owners.models import Captain

        try:
            return Captain.objects.get(license_number=license_number)
        except Captain.DoesNotExist:
            if not dry_run:
                return Captain.objects.create(
                    full_name=captain_name,
                    license_number=license_number,
                    owner=owner,
                )
            return Captain(full_name=captain_name, license_number=license_number, owner=owner)

    @staticmethod
    def _get_or_create_quota_api(ship, year, quota_amount_str):
        from ships.models import Quota

        try:
            return Quota.objects.get(ship=ship, year=year, is_active=True)
        except Quota.DoesNotExist:
            if quota_amount_str:
                try:
                    quota_amount = float(quota_amount_str)
                    return Quota.objects.create(
                        ship=ship,
                        year=year,
                        quota=quota_amount,
                        remaining_quota=quota_amount,
                    )
                except ValueError:
                    pass
        return None

    @staticmethod
    def _validate_catch_data_api(catch_data, ship, dry_run=False):
        from fish.models import FishSpecies
        from regions.application.region_service import RegionApplicationService

        validated_details = []
        for detail in catch_data['catch_details']:
            try:
                fish_species = FishSpecies.objects.get(name=detail['fish_species_name'])
            except FishSpecies.DoesNotExist:
                if not dry_run:
                    fish_species = FishSpecies.objects.create(
                        name=detail['fish_species_name'],
                        description=f"Auto-created from import: {detail['fish_species_name']}",
                    )
                else:
                    fish_species = FishSpecies(name=detail['fish_species_name'])

            has_wpp_input = bool(
                detail.get('wpp_id') or detail.get('wpp_code') or detail.get('wpp_name')
            )
            wpp = (
                RegionApplicationService.resolve_fishing_area(
                    wpp_id=detail.get('wpp_id'),
                    wpp_code=detail.get('wpp_code'),
                    wpp_name=detail.get('wpp_name'),
                )
                if has_wpp_input
                else getattr(ship, 'wpp', None)
            )

            validated_details.append({
                'fish_species': fish_species.id,
                'quantity': float(detail['quantity'] or 0),
                'unit': detail.get('unit', 'kg'),
                'value': float(detail['value']) if detail.get('value') else None,
                'notes': detail.get('notes') or '',
                'wpp': wpp.id if wpp else None,
                'tarif_index': 0,
                'pnkp': 0,
                'pnbp': 0,
            })

        return {
            'ship': ship.registration_number,
            'catch_date': catch_data['catch_date'],
            'catch_type': catch_data.get('catch_type', ''),
            'location_latitude': catch_data.get('location_latitude') or 0,
            'location_longitude': catch_data.get('location_longitude') or 0,
            'description': catch_data.get('description', ''),
            'catch_details': validated_details,
        }
