"""URL routes for the lostfound app (Lab 3)."""
from django.urls import path

from . import views

urlpatterns = [
    # Public pages and authentication
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('signup/', views.signup_view, name='signup'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # User area
    path('dashboard/', views.dashboard, name='dashboard'),
    path('profile/', views.profile, name='profile'),
    path('report/lost/', views.report_lost, name='report_lost'),
    path('report/found/', views.report_found, name='report_found'),
    path('my-reports/', views.my_reports, name='my_reports'),

    # Listings, search and item CRUD
    path('items/<str:kind>/', views.item_list, name='item_list'),
    path('search/', views.search, name='search'),
    path('items/<str:kind>/<int:pk>/', views.item_detail, name='item_detail'),
    path('items/<str:kind>/<int:pk>/edit/', views.edit_item, name='edit_item'),
    path('items/<str:kind>/<int:pk>/status/', views.update_item_status, name='update_item_status'),
    path('items/<str:kind>/<int:pk>/delete/', views.delete_item, name='delete_item'),

    # AI matching and verification
    path('matches/<int:pk>/', views.match_results, name='match_results'),
    path('matches/<int:pk>/refresh/', views.refresh_matches, name='refresh_matches'),
    path('verify/<int:match_id>/', views.verification, name='verification'),
    path('verifications/', views.verification_list, name='verification_list'),
    path('verifications/<int:pk>/review/', views.review_verification, name='review_verification'),

    # Notifications and complaints
    path('notifications/', views.notifications, name='notifications'),
    path('notifications/read-all/', views.notifications_mark_all_read, name='notifications_mark_all_read'),
    path('notifications/<int:pk>/read/', views.notification_read, name='notification_read'),
    path('complaint/', views.complaint, name='complaint'),

    # Administrator module
    path('panel/', views.admin_dashboard, name='admin_dashboard'),
    path('panel/users/', views.admin_manage_users, name='admin_manage_users'),
    path('panel/users/<int:pk>/toggle/', views.admin_toggle_user, name='admin_toggle_user'),
    path('panel/users/<int:pk>/delete/', views.admin_delete_user, name='admin_delete_user'),
    path('panel/reports/', views.admin_manage_reports, name='admin_manage_reports'),
    path('panel/reports/<str:kind>/<int:pk>/review/', views.admin_review_report, name='admin_review_report'),
    path('panel/verifications/', views.admin_manage_verifications, name='admin_manage_verifications'),
    path('panel/complaints/', views.admin_manage_complaints, name='admin_manage_complaints'),
    path('panel/complaints/<int:pk>/respond/', views.admin_respond_complaint, name='admin_respond_complaint'),
]
