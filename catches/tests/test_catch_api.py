"""API endpoint tests for the catches app."""

from datetime import date
from decimal import Decimal

from django.apps import apps
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

User = get_user_model()


class FishCatchAPITestCase(TestCase):
    """Test cases for FishCatch API endpoints"""

    def setUp(self):
        self.client = APIClient()

        # Create test user
        self.user = User.objects.create_user(
            username='testuser',
            password='testpass123'
        )

        # Create test dependencies
        Ship = apps.get_model('ships', 'Ship')
        Owner = apps.get_model('owners', 'Owner')
        Captain = apps.get_model('owners', 'Captain')

        # Create owner and link to test user
        self.owner = Owner.objects.create(
            full_name='Test Owner',
            owner_type='individual'
        )
        self.user.owner = self.owner
        self.user.save(update_fields=['owner'])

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

    def test_list_fish_catches_unauthenticated(self):
        """Test that unauthenticated users cannot list fish catches without login"""
        response = self.client.get(reverse('fishcatch-list'))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_create_fish_catch_authenticated(self):
        """Test that authenticated users can create fish catches"""
        self.client.force_authenticate(user=self.user)

        data = {
            'ship': self.ship.registration_number,
            'catch_date': '2024-01-15',
            'catch_type': 'pelagic',
            'location_latitude': '-6.2088',
            'location_longitude': '106.8456',
            'description': 'Test catch via API'
        }

        response = self.client.post(reverse('fishcatch-list'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # Verify the catch was created
        FishCatch = apps.get_model('catches', 'FishCatch')
        catch = FishCatch.objects.get(description='Test catch via API')
        self.assertEqual(catch.ship, self.ship)
        self.assertEqual(catch.catch_date, date(2024, 1, 15))

    def test_create_fish_catch_unauthenticated(self):
        """Test that unauthenticated users cannot create fish catches"""
        data = {
            'ship': self.ship.registration_number,
            'catch_date': '2024-01-15',
            'catch_type': 'pelagic',
            'location_latitude': '-6.2088',
            'location_longitude': '106.8456',
            'description': 'Test catch via API'
        }

        response = self.client.post(reverse('fishcatch-list'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class FishCatchWithDetailsAPITestCase(TestCase):
    """Test cases for FishCatchWithDetails API endpoints"""

    def setUp(self):
        self.client = APIClient()

        # Create test user
        self.user = User.objects.create_user(
            username='testuser',
            password='testpass123'
        )

        # Create test dependencies
        Ship = apps.get_model('ships', 'Ship')
        Owner = apps.get_model('owners', 'Owner')
        Captain = apps.get_model('owners', 'Captain')
        FishSpecies = apps.get_model('fish', 'FishSpecies')

        # Create owner and link to test user
        self.owner = Owner.objects.create(
            full_name='Test Owner',
            owner_type='individual'
        )
        self.user.owner = self.owner
        self.user.save(update_fields=['owner'])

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
        self.fish_species1 = FishSpecies.objects.create(
            name='Tuna Sirip Kuning',
            scientific_name='Thunnus albacares'
        )

        self.fish_species2 = FishSpecies.objects.create(
            name='Ikan Kakap',
            scientific_name='Lutjanus campechanus'
        )

    def test_create_fish_catch_with_details_authenticated(self):
        """Test creating fish catch with details via API"""
        self.client.force_authenticate(user=self.user)

        data = {
            'ship': self.ship.registration_number,
            'catch_date': '2024-01-15',
            'catch_type': 'pelagic',
            'location_latitude': '-6.2088',
            'location_longitude': '106.8456',
            'description': 'Test catch with details',
            'catch_details': [
                {
                    'fish_species': self.fish_species1.id,
                    'quantity': '150.50',
                    'unit': 'kg',
                    'value': '750000.00',
                    'notes': 'Good catch'
                },
                {
                    'fish_species': self.fish_species2.id,
                    'quantity': '75.25',
                    'unit': 'kg',
                    'value': '375000.00',
                    'notes': 'Medium catch'
                }
            ]
        }

        response = self.client.post(reverse('fishcatch-with-details-list'), data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # Verify the catch and details were created
        FishCatch = apps.get_model('catches', 'FishCatch')
        CatchDetail = apps.get_model('catches', 'CatchDetail')

        catch = FishCatch.objects.get(description='Test catch with details')
        self.assertEqual(catch.ship, self.ship)

        details = CatchDetail.objects.filter(fish_catch=catch)
        self.assertEqual(details.count(), 2)

        # Check first detail
        detail1 = details.filter(fish_species=self.fish_species1).first()
        self.assertEqual(detail1.quantity, Decimal('150.50'))
        self.assertEqual(detail1.unit, 'kg')
        self.assertEqual(detail1.value, Decimal('750000.00'))
        self.assertEqual(detail1.notes, 'Good catch')

    def test_download_template(self):
        """Test downloading CSV template"""
        response = self.client.get(reverse('fishcatch-with-details-download-template'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('attachment; filename="catch_data_import_template.csv"', response['Content-Disposition'])

        # Check CSV content
        content = response.content.decode('utf-8')
        self.assertIn('ship_registration', content)
        self.assertIn('fish_species_name', content)
        self.assertIn('Tuna Sirip Kuning', content)
