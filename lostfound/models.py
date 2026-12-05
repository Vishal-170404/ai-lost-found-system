"""Database models for the AI Lost and Found Verification System (Lab 3 and 5)."""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.db.models.signals import post_save
from django.dispatch import receiver

from .utils import validate_image_extension, validate_image_size, validate_not_future

CATEGORY_CHOICES = [
    ('accessories', 'Accessories'),
    ('electronics', 'Electronics'),
    ('documents', 'Documents'),
    ('bags', 'Bags'),
    ('keys', 'Keys'),
    ('clothing', 'Clothing'),
    ('other', 'Other'),
]

ITEM_STATUS_CHOICES = [
    ('open', 'Open'),
    ('matched', 'Matched'),
    ('claimed', 'Claimed'),
    ('closed', 'Closed'),
]

REVIEW_STATUS_CHOICES = [
    ('pending_review', 'Pending Review'),
    ('approved', 'Approved'),
    ('rejected', 'Rejected'),
]

VERIFICATION_STATUS_CHOICES = [
    ('pending', 'Pending'),
    ('approved', 'Approved'),
    ('rejected', 'Rejected'),
]

phone_validator = RegexValidator(
    regex=r'^\+?[0-9]{10,15}$',
    message='Enter a valid phone number (10 to 15 digits, optional leading +).',
)


class UserProfile(models.Model):
    """One-to-one extension of Django's User (phone, address, profile photo)."""
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile'
    )
    phone = models.CharField(max_length=16, blank=True, validators=[phone_validator])
    address = models.CharField(max_length=255, blank=True)
    profile_image = models.ImageField(
        upload_to='profile_images/', blank=True, null=True,
        validators=[validate_image_extension, validate_image_size],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Profile of {self.user.username}'


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_profile(sender, instance, created, **kwargs):
    """Every new user automatically gets an (empty) profile."""
    if created:
        UserProfile.objects.get_or_create(user=instance)


class BaseItem(models.Model):
    """Abstract base: fields shared by LostItem and FoundItem (creates no table)."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='%(class)ss'
    )
    item_name = models.CharField(max_length=150)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='other')
    description = models.TextField()
    color = models.CharField(max_length=40, blank=True)
    brand = models.CharField(max_length=80, blank=True)
    image = models.ImageField(
        upload_to='item_images/', blank=True, null=True,
        validators=[validate_image_extension, validate_image_size],
    )
    status = models.CharField(max_length=10, choices=ITEM_STATUS_CHOICES, default='open')
    review_status = models.CharField(
        max_length=15, choices=REVIEW_STATUS_CHOICES, default='pending_review'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'review_status'], name='%(class)s_status_idx'),
            models.Index(fields=['category'], name='%(class)s_category_idx'),
            models.Index(fields=['created_at'], name='%(class)s_created_idx'),
        ]

    def __str__(self):
        return f'{self.item_name} ({self.get_status_display()})'


class LostItem(BaseItem):
    kind = 'lost'
    location_lost = models.CharField(max_length=200)
    date_lost = models.DateField(validators=[validate_not_future])

    @property
    def location(self):
        return self.location_lost

    @property
    def event_date(self):
        return self.date_lost


class FoundItem(BaseItem):
    kind = 'found'
    CONTACT_CHOICES = [
        ('platform', 'Through this platform'),
        ('admin', 'Through the administrator'),
    ]
    location_found = models.CharField(max_length=200)
    date_found = models.DateField(validators=[validate_not_future])
    contact_preference = models.CharField(
        max_length=20, choices=CONTACT_CHOICES, default='platform'
    )

    @property
    def location(self):
        return self.location_found

    @property
    def event_date(self):
        return self.date_found


class MatchResult(models.Model):
    """A computed AI comparison between one lost item and one found item."""
    LEVEL_CHOICES = [('high', 'High'), ('medium', 'Medium'), ('low', 'Low')]

    lost_item = models.ForeignKey(LostItem, on_delete=models.CASCADE, related_name='matches')
    found_item = models.ForeignKey(FoundItem, on_delete=models.CASCADE, related_name='matches')
    text_score = models.DecimalField(
        max_digits=5, decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    # NULL when either item has no usable photograph
    image_score = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    overall_score = models.DecimalField(
        max_digits=5, decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    match_level = models.CharField(max_length=10, choices=LEVEL_CHOICES, default='low')
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-overall_score']
        constraints = [
            models.UniqueConstraint(fields=['lost_item', 'found_item'], name='unique_lost_found_pair'),
            models.CheckConstraint(
                condition=Q(text_score__gte=0, text_score__lte=100), name='text_score_0_100'),
            models.CheckConstraint(
                condition=Q(overall_score__gte=0, overall_score__lte=100), name='overall_score_0_100'),
            models.CheckConstraint(
                condition=Q(image_score__isnull=True) | Q(image_score__gte=0, image_score__lte=100),
                name='image_score_0_100_or_null'),
        ]
        indexes = [models.Index(fields=['overall_score'], name='match_overall_idx')]

    @staticmethod
    def level_for(score):
        """High 85-100, Medium 60-84, Low below 60."""
        if score >= 85:
            return 'high'
        if score >= 60:
            return 'medium'
        return 'low'

    def save(self, *args, **kwargs):
        self.match_level = self.level_for(self.overall_score)
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.lost_item.item_name} <-> {self.found_item.item_name} ({self.overall_score}%)'


class VerificationRequest(models.Model):
    """Ownership proof submitted by the lost-item reporter for one match."""
    match = models.ForeignKey(
        MatchResult, on_delete=models.CASCADE, related_name='verification_requests'
    )
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='verification_requests'
    )
    # PRIVATE: shown only to the requester, the finder and administrators.
    private_answers = models.TextField()
    status = models.CharField(max_length=10, choices=VERIFICATION_STATUS_CHOICES, default='pending')
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='reviewed_verifications',
    )
    reviewer_note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['match', 'requester'], name='unique_request_per_match_user'),
        ]
        indexes = [models.Index(fields=['status'], name='verification_status_idx')]

    def __str__(self):
        return f'Request #{self.pk} by {self.requester.username} ({self.get_status_display()})'


class Notification(models.Model):
    TYPE_CHOICES = [
        ('match', 'Match'), ('verification', 'Verification'),
        ('report', 'Report'), ('system', 'System'),
    ]
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications'
    )
    message = models.CharField(max_length=255)
    notification_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='system')
    link_url = models.CharField(max_length=200, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'is_read'], name='notification_user_read_idx')]

    def __str__(self):
        return f'{self.user.username}: {self.message[:40]}'


class Complaint(models.Model):
    STATUS_CHOICES = [('open', 'Open'), ('resolved', 'Resolved')]
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='complaints'
    )
    subject = models.CharField(max_length=150)
    message = models.TextField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='open')
    admin_response = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.subject} ({self.get_status_display()})'
