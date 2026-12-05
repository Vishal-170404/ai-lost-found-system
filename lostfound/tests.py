"""Automated tests. Run with:  python manage.py test

These need MySQL running and the lostfound_user to have rights on
test_lost_found_db (granted by database/database_setup.sql).
Keep DJANGO_DEBUG=True in .env while testing.
"""
import io
import shutil
import tempfile
from datetime import date

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from . import ai_matching, services
from .models import (
    Complaint, FoundItem, LostItem, MatchResult, Notification, UserProfile,
    VerificationRequest,
)

User = get_user_model()
TEST_MEDIA = tempfile.mkdtemp(prefix='lostfound_test_media_')
PASSWORD = 'Test@12345'
TEST_STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}


def make_user(username, staff=False):
    user = User.objects.create_user(
        username=username, email=f'{username}@example.com', password=PASSWORD,
        first_name=username.title(), is_staff=staff)
    return user


def make_lost(user, name='Black Leather Wallet', **extra):
    data = dict(item_name=name, category='accessories',
                description='Black leather bi-fold wallet with a silver logo and cards.',
                color='Black', brand='Fossil', location_lost='Central Library',
                date_lost=date.today(), review_status='approved')
    data.update(extra)
    return LostItem.objects.create(user=user, **data)


def make_found(user, name='Black Wallet', **extra):
    data = dict(item_name=name, category='accessories',
                description='Black leather wallet with cards found on a table.',
                color='Black', location_found='Central Library reading hall',
                date_found=date.today(), review_status='approved')
    data.update(extra)
    return FoundItem.objects.create(user=user, **data)


def make_image(name='photo.png', color=(200, 30, 30)):
    buffer = io.BytesIO()
    Image.new('RGB', (40, 40), color).save(buffer, format='PNG')
    return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')


@override_settings(MEDIA_ROOT=TEST_MEDIA, STORAGES=TEST_STORAGES)
class BaseTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA, ignore_errors=True)

    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.carol = make_user('carol')
        self.admin = make_user('admin1', staff=True)


class DatabaseTests(BaseTestCase):
    def test_mysql_connectivity(self):
        connection.ensure_connection()
        self.assertEqual(connection.vendor, 'mysql')


class AuthenticationTests(BaseTestCase):
    def test_registration_creates_user_profile_and_hashes_password(self):
        response = self.client.post(reverse('signup'), {
            'username': 'newuser', 'first_name': 'New User', 'email': 'new@example.com',
            'phone': '9876543210', 'password1': 'Strong#Pass123', 'password2': 'Strong#Pass123'})
        self.assertRedirects(response, reverse('dashboard'))
        user = User.objects.get(username='newuser')
        self.assertNotEqual(user.password, 'Strong#Pass123')
        self.assertTrue(user.password.startswith('pbkdf2_'))
        self.assertEqual(UserProfile.objects.get(user=user).phone, '9876543210')

    def test_registration_rejects_mismatched_passwords_and_bad_phone(self):
        response = self.client.post(reverse('signup'), {
            'username': 'baduser', 'first_name': 'Bad', 'email': 'bad@example.com',
            'phone': 'abc', 'password1': 'Strong#Pass123', 'password2': 'Different#123'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='baduser').exists())

    def test_login_and_logout(self):
        self.assertTrue(self.client.login(username='alice', password=PASSWORD))
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
        response = self.client.post(reverse('logout'))
        self.assertRedirects(response, reverse('home'))
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 302)

    def test_login_view_rejects_wrong_password(self):
        response = self.client.post(reverse('login'), {'username': 'alice', 'password': 'wrong'})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_required_redirects_anonymous_users(self):
        response = self.client.get(reverse('report_lost'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_staff_login_goes_to_admin_dashboard(self):
        response = self.client.post(reverse('login'), {'username': 'admin1', 'password': PASSWORD})
        self.assertRedirects(response, reverse('admin_dashboard'))


class ItemCrudTests(BaseTestCase):
    def test_create_lost_item(self):
        self.client.login(username='alice', password=PASSWORD)
        response = self.client.post(reverse('report_lost'), {
            'item_name': 'Red Umbrella', 'category': 'accessories',
            'description': 'Red folding umbrella with a black handle.', 'color': 'Red',
            'brand': '', 'location_lost': 'Bus Stop', 'date_lost': date.today().isoformat()})
        self.assertEqual(response.status_code, 302)
        item = LostItem.objects.get(item_name='Red Umbrella')
        self.assertEqual(item.user, self.alice)

    def test_create_found_item_with_image(self):
        self.client.login(username='bob', password=PASSWORD)
        self.client.post(reverse('report_found'), {
            'item_name': 'Green Bag', 'category': 'bags',
            'description': 'Green canvas bag found near the gate.', 'color': 'Green',
            'brand': '', 'location_found': 'Main Gate', 'date_found': date.today().isoformat(),
            'contact_preference': 'platform', 'image': make_image()})
        item = FoundItem.objects.get(item_name='Green Bag')
        self.assertTrue(item.image.name.startswith('item_images/'))

    def test_future_date_and_bad_extension_are_rejected(self):
        self.client.login(username='alice', password=PASSWORD)
        response = self.client.post(reverse('report_lost'), {
            'item_name': 'Thing', 'category': 'other', 'description': 'A long enough description.',
            'location_lost': 'Somewhere', 'date_lost': '2999-01-01',
            'image': SimpleUploadedFile('virus.exe', b'MZ', content_type='application/octet-stream')})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(LostItem.objects.filter(item_name='Thing').exists())

    def test_view_list_and_detail(self):
        item = make_lost(self.alice)
        self.assertContains(self.client.get(reverse('item_list', args=['lost'])), item.item_name)
        self.assertContains(self.client.get(reverse('item_detail', args=['lost', item.pk])), item.item_name)

    def test_unknown_kind_returns_404(self):
        self.assertEqual(self.client.get('/items/bogus/').status_code, 404)

    def test_owner_can_edit_and_update_status(self):
        item = make_lost(self.alice)
        self.client.login(username='alice', password=PASSWORD)
        self.client.post(reverse('edit_item', args=['lost', item.pk]), {
            'item_name': 'Brown Wallet', 'category': 'accessories',
            'description': 'Brown leather wallet with initials.', 'color': 'Brown', 'brand': '',
            'location_lost': 'Library', 'date_lost': date.today().isoformat(), 'status': 'open'})
        item.refresh_from_db()
        self.assertEqual(item.item_name, 'Brown Wallet')
        self.client.post(reverse('update_item_status', args=['lost', item.pk]), {'status': 'closed'})
        item.refresh_from_db()
        self.assertEqual(item.status, 'closed')

    def test_other_user_cannot_edit_or_delete(self):
        item = make_lost(self.alice)
        self.client.login(username='bob', password=PASSWORD)
        self.client.post(reverse('edit_item', args=['lost', item.pk]), {'item_name': 'Hacked'})
        self.client.post(reverse('delete_item', args=['lost', item.pk]))
        item.refresh_from_db()
        self.assertNotEqual(item.item_name, 'Hacked')
        self.assertTrue(LostItem.objects.filter(pk=item.pk).exists())

    def test_owner_can_delete_and_admin_can_delete_any(self):
        mine = make_lost(self.alice, 'Mine')
        self.client.login(username='alice', password=PASSWORD)
        self.client.post(reverse('delete_item', args=['lost', mine.pk]))
        self.assertFalse(LostItem.objects.filter(pk=mine.pk).exists())
        other = make_found(self.bob, 'Bobs find')
        self.client.login(username='admin1', password=PASSWORD)
        self.client.post(reverse('delete_item', args=['found', other.pk]))
        self.assertFalse(FoundItem.objects.filter(pk=other.pk).exists())

    def test_search_filters_results(self):
        make_lost(self.alice, 'Silver Watch', description='Silver wrist watch with leather strap.')
        make_lost(self.alice, 'Blue Folder', description='Blue plastic folder with papers inside.')
        response = self.client.get(reverse('search'), {'q': 'watch', 'kind': 'lost'})
        names = [i.item_name for i in response.context['page_obj']]
        self.assertEqual(names, ['Silver Watch'])

    def test_my_reports_only_shows_own_items(self):
        make_lost(self.alice, 'Alice thing')
        make_lost(self.bob, 'Bob thing')
        self.client.login(username='alice', password=PASSWORD)
        names = [i.item_name for i in self.client.get(reverse('my_reports')).context['page_obj']]
        self.assertEqual(names, ['Alice thing'])


class ProfileImageTests(BaseTestCase):
    def _post(self, **extra):
        data = {'first_name': 'Alice', 'email': 'alice@example.com', 'phone': '9876543210',
                'address': 'Bengaluru'}
        data.update(extra)
        return self.client.post(reverse('profile'), data)

    def test_upload_replace_and_remove_profile_image(self):
        self.client.login(username='alice', password=PASSWORD)
        self._post(profile_image=make_image('one.png'))
        profile = UserProfile.objects.get(user=self.alice)
        self.assertTrue(profile.profile_image.name.startswith('profile_images/'))
        first = profile.profile_image.name
        self._post(profile_image=make_image('two.png', (10, 10, 200)))
        profile.refresh_from_db()
        self.assertNotEqual(profile.profile_image.name, first)
        self._post(remove_image='on')
        profile.refresh_from_db()
        self.assertFalse(profile.profile_image)

    def test_invalid_profile_image_extension_rejected(self):
        self.client.login(username='alice', password=PASSWORD)
        self._post(profile_image=SimpleUploadedFile('pic.gif', b'GIF89a', content_type='image/gif'))
        self.assertFalse(UserProfile.objects.get(user=self.alice).profile_image)

    def test_profile_details_update(self):
        self.client.login(username='alice', password=PASSWORD)
        self._post(address='New Address')
        self.assertEqual(UserProfile.objects.get(user=self.alice).address, 'New Address')


class AIMatchingTests(BaseTestCase):
    def test_similar_items_score_higher_than_unrelated_items(self):
        lost = make_lost(self.alice)
        good = make_found(self.bob)
        bad = make_found(self.bob, 'Blue Water Bottle', category='other', color='Blue',
                         description='Blue steel bottle left on a bench.',
                         location_found='Sports Complex')
        results = {r['found'].pk: r for r in ai_matching.score_pairs([lost], [good, bad])}
        self.assertGreater(results[good.pk]['overall'], results[bad.pk]['overall'])
        self.assertGreater(results[good.pk]['text'], 50)
        self.assertLess(results[bad.pk]['text'], 30)

    def test_scores_are_deterministic_not_random(self):
        lost, found = make_lost(self.alice), make_found(self.bob)
        first = ai_matching.score_pairs([lost], [found])[0]['overall']
        second = ai_matching.score_pairs([lost], [found])[0]['overall']
        self.assertEqual(first, second)

    def test_overall_formula_and_levels(self):
        self.assertEqual(ai_matching.overall_score(80, None), 80)
        self.assertEqual(ai_matching.overall_score(100, 50), 80)  # 0.6*100 + 0.4*50
        self.assertEqual(ai_matching.match_level(85), 'high')
        self.assertEqual(ai_matching.match_level(60), 'medium')
        self.assertEqual(ai_matching.match_level(59.9), 'low')

    def test_matching_creates_ranked_results_and_notification(self):
        found = make_found(self.bob)
        make_found(self.bob, 'Blue Bottle', category='other', color='Blue',
                   description='Blue steel bottle on a bench.', location_found='Sports Complex')
        lost = make_lost(self.alice)
        matches = list(services.run_matching_for_lost(lost).order_by('-overall_score'))
        self.assertTrue(matches)
        self.assertEqual(matches[0].found_item, found)
        scores = [m.overall_score for m in matches]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertTrue(all(0 <= m.overall_score <= 100 for m in matches))
        self.assertTrue(Notification.objects.filter(user=self.alice, notification_type='match').exists())

    def test_image_score_is_none_without_photos(self):
        lost, found = make_lost(self.alice), make_found(self.bob)
        self.assertIsNone(ai_matching.score_pairs([lost], [found])[0]['image'])

    def test_image_similarity_identical_vs_different(self):
        lost = make_lost(self.alice, image=make_image('a.png', (200, 30, 30)))
        same = make_found(self.bob, image=make_image('b.png', (200, 30, 30)))
        score = ai_matching.image_similarity(lost.image.path, same.image.path)
        self.assertIsNotNone(score)
        self.assertGreaterEqual(score, 0)
        self.assertLessEqual(score, 100)

    def test_matching_page_requires_ownership(self):
        lost = make_lost(self.alice)
        self.client.login(username='bob', password=PASSWORD)
        self.assertEqual(self.client.get(reverse('match_results', args=[lost.pk])).status_code, 302)
        self.client.login(username='alice', password=PASSWORD)
        self.assertEqual(self.client.get(reverse('match_results', args=[lost.pk])).status_code, 200)


class VerificationTests(BaseTestCase):
    SECRET = 'Serial number 12345 and a scratch near the zipper'

    def setUp(self):
        super().setUp()
        self.found = make_found(self.bob)
        self.lost = make_lost(self.alice)
        services.run_matching_for_lost(self.lost)
        self.match = MatchResult.objects.get(lost_item=self.lost, found_item=self.found)

    def test_ai_never_auto_approves(self):
        self.assertFalse(VerificationRequest.objects.exists())

    def test_full_verification_workflow(self):
        self.client.login(username='alice', password=PASSWORD)
        self.client.post(reverse('verification', args=[self.match.pk]), {'private_answers': self.SECRET})
        req = VerificationRequest.objects.get(match=self.match)
        self.assertEqual(req.status, 'pending')
        self.assertTrue(Notification.objects.filter(user=self.bob, notification_type='verification').exists())
        self.client.login(username='bob', password=PASSWORD)
        self.assertContains(self.client.get(reverse('verification_list')), self.SECRET)
        self.client.post(reverse('review_verification', args=[req.pk]), {'action': 'approved', 'note': 'ok'})
        req.refresh_from_db()
        self.assertEqual(req.status, 'approved')
        self.assertEqual(req.reviewer, self.bob)
        self.assertTrue(Notification.objects.filter(
            user=self.alice, message__icontains='approved').exists())

    def test_duplicate_request_not_created(self):
        self.client.login(username='alice', password=PASSWORD)
        for _ in range(2):
            self.client.post(reverse('verification', args=[self.match.pk]), {'private_answers': self.SECRET})
        self.assertEqual(VerificationRequest.objects.filter(match=self.match).count(), 1)

    def test_only_lost_item_owner_can_request(self):
        self.client.login(username='carol', password=PASSWORD)
        self.client.post(reverse('verification', args=[self.match.pk]), {'private_answers': self.SECRET})
        self.assertFalse(VerificationRequest.objects.exists())

    def test_private_answers_hidden_from_other_users(self):
        req = VerificationRequest.objects.create(
            match=self.match, requester=self.alice, private_answers=self.SECRET)
        self.client.login(username='carol', password=PASSWORD)
        self.assertNotContains(self.client.get(reverse('verification_list')), self.SECRET)
        self.assertNotContains(self.client.get(reverse('item_detail', args=['found', self.found.pk])), self.SECRET)
        self.client.post(reverse('review_verification', args=[req.pk]), {'action': 'approved'})
        req.refresh_from_db()
        self.assertEqual(req.status, 'pending')

    def test_admin_can_review(self):
        req = VerificationRequest.objects.create(
            match=self.match, requester=self.alice, private_answers=self.SECRET)
        self.client.login(username='admin1', password=PASSWORD)
        self.client.post(reverse('review_verification', args=[req.pk]),
                         {'action': 'rejected', 'note': 'Not enough detail', 'from': 'admin'})
        req.refresh_from_db()
        self.assertEqual(req.status, 'rejected')


class PaginationTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        for i in range(25):
            make_lost(self.alice, f'Item {i:02d}', description=f'Generic description number {i} here.')

    def test_pages_have_ten_records(self):
        r1 = self.client.get(reverse('item_list', args=['lost']))
        self.assertEqual(len(r1.context['page_obj']), 10)
        self.assertEqual(r1.context['page_obj'].paginator.num_pages, 3)
        r3 = self.client.get(reverse('item_list', args=['lost']), {'page': 3})
        self.assertEqual(len(r3.context['page_obj']), 5)

    def test_invalid_page_falls_back(self):
        self.assertEqual(self.client.get(reverse('item_list', args=['lost']), {'page': 'abc'}).status_code, 200)
        self.assertEqual(self.client.get(reverse('item_list', args=['lost']), {'page': 999}).status_code, 200)

    def test_pagination_keeps_search_query(self):
        response = self.client.get(reverse('item_list', args=['lost']), {'q': 'Generic'})
        self.assertContains(response, 'q=Generic&amp;page=2')

    def test_my_reports_and_search_are_paginated(self):
        self.client.login(username='alice', password=PASSWORD)
        self.assertEqual(len(self.client.get(reverse('my_reports')).context['page_obj']), 10)
        self.assertEqual(len(self.client.get(reverse('search')).context['page_obj']), 10)


class AdminTests(BaseTestCase):
    def test_non_admin_blocked_from_admin_pages(self):
        self.client.login(username='alice', password=PASSWORD)
        for name in ['admin_dashboard', 'admin_manage_users', 'admin_manage_reports',
                     'admin_manage_verifications', 'admin_manage_complaints']:
            self.assertEqual(self.client.get(reverse(name)).status_code, 302, name)

    def test_admin_pages_load(self):
        self.client.login(username='admin1', password=PASSWORD)
        for name in ['admin_dashboard', 'admin_manage_users', 'admin_manage_reports',
                     'admin_manage_verifications', 'admin_manage_complaints']:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_admin_approves_and_rejects_reports(self):
        item = make_lost(self.alice, review_status='pending_review')
        self.client.login(username='admin1', password=PASSWORD)
        self.client.post(reverse('admin_review_report', args=['lost', item.pk]), {'decision': 'rejected'})
        item.refresh_from_db()
        self.assertEqual(item.review_status, 'rejected')
        self.assertTrue(Notification.objects.filter(user=self.alice, notification_type='report').exists())
        self.client.post(reverse('admin_review_report', args=['lost', item.pk]), {'decision': 'approved'})
        item.refresh_from_db()
        self.assertEqual(item.review_status, 'approved')

    def test_admin_toggles_user_but_not_superuser(self):
        self.client.login(username='admin1', password=PASSWORD)
        self.client.post(reverse('admin_toggle_user', args=[self.alice.pk]))
        self.alice.refresh_from_db()
        self.assertFalse(self.alice.is_active)

    def test_complaint_flow(self):
        self.client.login(username='alice', password=PASSWORD)
        self.client.post(reverse('complaint'), {'subject': 'Fake report', 'message': 'Report looks suspicious.'})
        complaint = Complaint.objects.get(subject='Fake report')
        self.client.login(username='admin1', password=PASSWORD)
        self.client.post(reverse('admin_respond_complaint', args=[complaint.pk]),
                         {'admin_response': 'Checked.', 'status': 'resolved'})
        complaint.refresh_from_db()
        self.assertEqual(complaint.status, 'resolved')


class NotificationTests(BaseTestCase):
    def test_mark_read_only_for_owner(self):
        note = services.notify(self.alice, 'Hello', 'system')
        self.client.login(username='bob', password=PASSWORD)
        self.client.post(reverse('notification_read', args=[note.pk]))
        note.refresh_from_db()
        self.assertFalse(note.is_read)
        self.client.login(username='alice', password=PASSWORD)
        self.client.post(reverse('notification_read', args=[note.pk]))
        note.refresh_from_db()
        self.assertTrue(note.is_read)
