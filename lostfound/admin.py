from django.contrib import admin

from .models import (
    Complaint, FoundItem, LostItem, MatchResult, Notification,
    UserProfile, VerificationRequest,
)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone', 'created_at')
    search_fields = ('user__username', 'phone')


@admin.register(LostItem)
class LostItemAdmin(admin.ModelAdmin):
    list_display = ('item_name', 'user', 'category', 'status', 'review_status', 'date_lost')
    list_filter = ('category', 'status', 'review_status')
    search_fields = ('item_name', 'description', 'brand', 'color')


@admin.register(FoundItem)
class FoundItemAdmin(admin.ModelAdmin):
    list_display = ('item_name', 'user', 'category', 'status', 'review_status', 'date_found')
    list_filter = ('category', 'status', 'review_status')
    search_fields = ('item_name', 'description', 'brand', 'color')


@admin.register(MatchResult)
class MatchResultAdmin(admin.ModelAdmin):
    list_display = ('lost_item', 'found_item', 'text_score', 'image_score', 'overall_score', 'match_level')
    list_filter = ('match_level',)


@admin.register(VerificationRequest)
class VerificationRequestAdmin(admin.ModelAdmin):
    list_display = ('id', 'requester', 'match', 'status', 'created_at')
    list_filter = ('status',)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'notification_type', 'is_read', 'created_at')
    list_filter = ('notification_type', 'is_read')


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ('subject', 'user', 'status', 'created_at')
    list_filter = ('status',)
