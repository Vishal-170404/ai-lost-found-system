"""Matching workflow + notification helpers (uses the ORM)."""
from django.db import transaction
from django.urls import reverse

from . import ai_matching
from .models import FoundItem, LostItem, MatchResult, Notification

ELIGIBLE_STATUSES = ['open', 'matched']


def notify(user, message, notification_type='system', link_url=''):
    """Create a notification (CREATE operation, Lab 5)."""
    return Notification.objects.create(
        user=user, message=message[:255], notification_type=notification_type,
        link_url=link_url,
    )


def _eligible_found():
    return FoundItem.objects.exclude(review_status='rejected').filter(
        status__in=ELIGIBLE_STATUSES).select_related('user')


def _eligible_lost():
    return LostItem.objects.exclude(review_status='rejected').filter(
        status__in=ELIGIBLE_STATUSES).select_related('user')


def _store(result):
    """Save one scored pair. Returns (MatchResult, created) or (None, False)."""
    if result['overall'] < ai_matching.MIN_STORE_SCORE:
        return None, False
    match, created = MatchResult.objects.update_or_create(
        lost_item=result['lost'], found_item=result['found'],
        defaults={
            'text_score': result['text'],
            'image_score': result['image'],
            'overall_score': result['overall'],
        },
    )
    return match, created


@transaction.atomic
def run_matching_for_lost(lost_item):
    """Compare one lost item with every eligible found item.

    The lost item's reporter is notified once if new Medium/High matches appear.
    """
    keep_ids = []
    new_good = 0
    if lost_item.review_status != 'rejected' and lost_item.status in ELIGIBLE_STATUSES:
        for result in ai_matching.score_pairs([lost_item], _eligible_found()):
            match, created = _store(result)
            if match:
                keep_ids.append(match.pk)
                if created and match.match_level in ('high', 'medium'):
                    new_good += 1
    # Remove stale matches, but never those that already have verification requests
    MatchResult.objects.filter(lost_item=lost_item).exclude(pk__in=keep_ids).filter(
        verification_requests__isnull=True).delete()
    if new_good:
        notify(
            lost_item.user,
            f'{new_good} possible match(es) found for your lost item "{lost_item.item_name}".',
            'match', reverse('match_results', args=[lost_item.pk]),
        )
    return MatchResult.objects.filter(lost_item=lost_item).select_related('found_item')


@transaction.atomic
def run_matching_for_found(found_item):
    """Compare a newly reported found item with every eligible lost item.

    Each affected lost-item reporter is notified of Medium/High matches.
    """
    if found_item.review_status == 'rejected':
        return 0
    notified = 0
    for result in ai_matching.score_pairs(_eligible_lost(), [found_item]):
        match, created = _store(result)
        if match and created and match.match_level in ('high', 'medium'):
            lost = result['lost']
            notify(
                lost.user,
                f'A found item may match your lost item "{lost.item_name}".',
                'match', reverse('match_results', args=[lost.pk]),
            )
            notified += 1
    return notified
