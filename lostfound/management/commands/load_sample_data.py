"""Load sample users and records for local testing.

Usage:  python manage.py load_sample_data
Safe to run more than once (existing records are not duplicated).
All sample users share the password  Demo@12345  (local testing only).
The AI matching is run on the loaded items, so match results exist immediately.
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from lostfound import services
from lostfound.models import Complaint, FoundItem, LostItem, Notification, UserProfile

CORE_LOST = [
    ('alice', 'Black Leather Wallet', 'accessories',
     'Black leather bi-fold wallet with a silver logo and several cards inside.',
     'Black', 'Fossil', 'Central Library, Main Road', 3),
    ('alice', 'Blue Steel Water Bottle', 'other',
     'Blue stainless steel water bottle with a dent near the bottom.',
     'Blue', 'Milton', 'Sports Complex', 5),
    ('bob', 'Silver Laptop Charger', 'electronics',
     'Silver 65W laptop charger with a white cable.',
     'Silver', 'Dell', 'Computer Lab Block B', 2),
]
CORE_FOUND = [
    ('bob', 'Black Wallet', 'accessories',
     'Black leather wallet with cards, found on a table in the reading hall.',
     'Black', '', 'Central Library reading hall', 2),
    ('bob', 'Car Keys with Red Keychain', 'keys',
     'Two keys on a red keychain with a small tag.',
     'Red', 'Honda', 'Parking Area A', 4),
    ('alice', 'Blue Bottle', 'other',
     'Blue steel bottle left on a bench near the ground.',
     'Blue', '', 'Sports Complex bench', 4),
]
# Extra rows so that pagination (10 per page) is visible
EXTRA_THINGS = [
    ('Umbrella', 'accessories', 'Folding umbrella with a wooden handle.', 'Green'),
    ('Backpack', 'bags', 'Canvas backpack with two front pockets and a keychain.', 'Grey'),
    ('Earbuds Case', 'electronics', 'White wireless earbuds charging case with a scratch.', 'White'),
    ('Student ID Card', 'documents', 'University student identity card in a clear holder.', 'White'),
    ('Winter Jacket', 'clothing', 'Warm winter jacket with a hood and zipper pockets.', 'Navy'),
    ('Spectacles', 'accessories', 'Black rimmed prescription spectacles in a brown case.', 'Black'),
]
PLACES = ['Main Gate', 'Cafeteria', 'Bus Stop 12', 'Admin Block', 'Hostel Lobby', 'Auditorium']


class Command(BaseCommand):
    help = 'Creates sample users, lost/found items, a notification and a complaint.'

    def handle(self, *args, **options):
        User = get_user_model()
        today = timezone.localdate()
        users = {}
        for username, email, first_name, phone in [
            ('alice', 'alice@example.com', 'Alice Rao', '9876543210'),
            ('bob', 'bob@example.com', 'Bob Mehta', '9123456780'),
        ]:
            user, created = User.objects.get_or_create(
                username=username, defaults={'email': email, 'first_name': first_name})
            if created:
                user.set_password('Demo@12345')  # hashed, never stored as plain text
                user.save()
            UserProfile.objects.filter(user=user).update(phone=phone)
            users[username] = user

        rows_lost = list(CORE_LOST)
        rows_found = list(CORE_FOUND)
        for index, (name, category, description, color) in enumerate(EXTRA_THINGS * 2):
            place = PLACES[index % len(PLACES)]
            owner_l = 'alice' if index % 2 == 0 else 'bob'
            owner_f = 'bob' if index % 2 == 0 else 'alice'
            suffix = f' #{index + 1}'
            rows_lost.append((owner_l, name + suffix, category, description, color, '',
                              place, 6 + index))
            rows_found.append((owner_f, name + suffix + ' (found)', category, description, color, '',
                               place, 4 + index))

        for username, name, category, description, color, brand, place, days in rows_lost:
            LostItem.objects.get_or_create(
                user=users[username], item_name=name,
                defaults={'category': category, 'description': description, 'color': color,
                          'brand': brand, 'location_lost': place,
                          'date_lost': today - timedelta(days=days), 'review_status': 'approved'})
        for username, name, category, description, color, brand, place, days in rows_found:
            FoundItem.objects.get_or_create(
                user=users[username], item_name=name,
                defaults={'category': category, 'description': description, 'color': color,
                          'brand': brand, 'location_found': place,
                          'date_found': today - timedelta(days=days), 'review_status': 'approved'})

        Notification.objects.get_or_create(
            user=users['alice'], message='Welcome to the AI Lost and Found Verification System.',
            defaults={'notification_type': 'system'})
        Complaint.objects.get_or_create(
            user=users['bob'], subject='Sample complaint',
            defaults={'message': 'This is a sample complaint used for testing the admin pages.'})

        # Run the real AI matching on the loaded records
        for lost in LostItem.objects.all():
            services.run_matching_for_lost(lost)

        self.stdout.write(self.style.SUCCESS(
            f'Sample data ready: {User.objects.count()} users, {LostItem.objects.count()} lost items, '
            f'{FoundItem.objects.count()} found items. Login: alice / Demo@12345 or bob / Demo@12345'))
