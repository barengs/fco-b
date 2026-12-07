"""Model tests for the catches app."""

from datetime import date
from decimal import Decimal

from django.apps import apps
from django.test import TestCase


class FishCatchModelTestCase(TestCase):
    """Test cases for FishCatch model"""

    def setUp(self):
        # Create test dependencies
        Ship = apps.get_model('ships', 'Ship')
        Owner = apps.get_model('owners', 'Owner')
        Captain = apps.get_model('owners', 'Captain')

        # Create owner
        self.owner = Owner.objects.create(
            full_name='Test Owner',
            owner_type='individual'
        )

        # Create captain
        self.captain = Captain.objects.create(
            full_name='Test Captain',
            license_number='CAPT123456',
            owner=self.owner
        )

        # Create ship
        self.ship = Ship.objects.create(
            name='Test Ship',
            registration_number='SHIP123',
            owner=self.owner,
            captain=self.captain
        )

    def test_fish_catch_creation(self):
        """Test creating a FishCatch instance"""
        FishCatch = apps.get_model('catches', 'FishCatch')

        catch = FishCatch.objects.create(
            ship=self.ship,
            catch_date=date(2024, 1, 15),
            catch_type='pelagic',
            location_latitude=Decimal('-6.2088'),
            location_longitude=Decimal('106.8456'),
            description='Test catch'
        )

        self.assertEqual(catch.ship, self.ship)
        self.assertEqual(catch.catch_date, date(2024, 1, 15))
        self.assertEqual(catch.catch_type, 'pelagic')
        self.assertEqual(catch.location_latitude, Decimal('-6.2088'))
        self.assertEqual(catch.location_longitude, Decimal('106.8456'))
        self.assertEqual(catch.description, 'Test catch')
        self.assertEqual(str(catch), f"Laporan penangkapan untuk {self.ship.name} pada {catch.catch_date}")

    def test_fish_catch_str_method(self):
        """Test the string representation of FishCatch"""
        FishCatch = apps.get_model('catches', 'FishCatch')

        catch = FishCatch.objects.create(
            ship=self.ship,
            catch_date=date(2024, 1, 15),
            catch_type='pelagic',
            location_latitude=Decimal('-6.2088'),
            location_longitude=Decimal('106.8456')
        )

        expected_str = f"Laporan penangkapan untuk {self.ship.name} pada {catch.catch_date}"
        self.assertEqual(str(catch), expected_str)


class CatchDetailModelTestCase(TestCase):
    """Test cases for CatchDetail model"""

    def setUp(self):
        # Create test dependencies
        Ship = apps.get_model('ships', 'Ship')
        Owner = apps.get_model('owners', 'Owner')
        Captain = apps.get_model('owners', 'Captain')
        FishSpecies = apps.get_model('fish', 'FishSpecies')
        FishingArea = apps.get_model('regions', 'FishingArea')
        FishCatch = apps.get_model('catches', 'FishCatch')

        # Create owner
        self.owner = Owner.objects.create(
            full_name='Test Owner',
            owner_type='individual'
        )

        # Create captain
        self.captain = Captain.objects.create(
            full_name='Test Captain',
            license_number='CAPT123456',
            owner=self.owner
        )

        # Create ship
        self.ship = Ship.objects.create(
            name='Test Ship',
            registration_number='SHIP123',
            owner=self.owner,
            captain=self.captain
        )

        # Create fish species
        self.fish_species = FishSpecies.objects.create(
            name='Test Fish',
            scientific_name='Test scientificus'
        )

        # Create fishing area
        self.fishing_area = FishingArea.objects.create(
            nama='WPP 711',
            code='711'
        )

        # Create fish catch
        self.fish_catch = FishCatch.objects.create(
            ship=self.ship,
            catch_date=date(2024, 1, 15),
            catch_type='pelagic',
            location_latitude=Decimal('-6.2088'),
            location_longitude=Decimal('106.8456')
        )

    def test_catch_detail_creation(self):
        """Test creating a CatchDetail instance"""
        CatchDetail = apps.get_model('catches', 'CatchDetail')

        detail = CatchDetail.objects.create(
            fish_catch=self.fish_catch,
            fish_species=self.fish_species,
            wpp=self.fishing_area,
            quantity=Decimal('100.50'),
            unit='kg',
            value=Decimal('500000.00'),
            notes='Test notes'
        )

        self.assertEqual(detail.fish_catch, self.fish_catch)
        self.assertEqual(detail.fish_species, self.fish_species)
        self.assertEqual(detail.wpp, self.fishing_area)
        self.assertEqual(detail.quantity, Decimal('100.50'))
        self.assertEqual(detail.unit, 'kg')
        self.assertEqual(detail.value, Decimal('500000.00'))
        self.assertEqual(detail.notes, 'Test notes')
        self.assertEqual(str(detail), f"{self.fish_species.name}: {detail.quantity} {detail.unit}")
