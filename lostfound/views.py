"""Views: authentication, CRUD (Django ORM), search, pagination, AI matching,
ownership verification, notifications and the administrator module."""
from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import services
from .forms import (
    ComplaintForm, ComplaintResponseForm, FoundItemEditForm, FoundItemForm,
    LoginForm, LostItemEditForm, LostItemForm, ProfileForm, ReviewForm,
    SignupForm, UserUpdateForm, VerificationForm,
)
from .models import (
    CATEGORY_CHOICES, Complaint, FoundItem, ITEM_STATUS_CHOICES, LostItem,
    MatchResult, Notification, REVIEW_STATUS_CHOICES, UserProfile,
    VerificationRequest,
)
from .utils import delete_file_field, paginate, query_without_page

User = get_user_model()

KIND_MODELS = {'lost': LostItem, 'found': FoundItem}
DISCLAIMER = ('AI similarity is only a suggestion. It is not proof of ownership '
              'and never approves a claim automatically.')


# ---------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------
def staff_required(view):
    """Only administrators (is_staff) may open the view."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            messages.error(request, 'Administrator access is required.')
            return redirect('dashboard')
        return view(request, *args, **kwargs)
    return wrapper


def get_item_or_404(kind, pk):
    model = KIND_MODELS.get(kind)
    if model is None:
        raise Http404('Unknown item type.')
    return get_object_or_404(model.objects.select_related('user'), pk=pk)


def can_manage(user, item):
    """Owners edit/delete their own reports; administrators manage all."""
    return user.is_authenticated and (user.is_staff or item.user_id == user.id)


def visible_items(model):
    """Public listings hide reports an administrator rejected."""
    return model.objects.exclude(review_status='rejected').select_related('user')


def apply_item_filters(request, queryset):
    q = request.GET.get('q', '').strip()
    category = request.GET.get('category', '')
    status = request.GET.get('status', '')
    if q:
        queryset = queryset.filter(
            Q(item_name__icontains=q) | Q(description__icontains=q) |
            Q(brand__icontains=q) | Q(color__icontains=q))
    if category:
        queryset = queryset.filter(category=category)
    if status:
        queryset = queryset.filter(status=status)
    return queryset


def filter_context(request):
    return {
        'q': request.GET.get('q', ''),
        'selected_category': request.GET.get('category', ''),
        'selected_status': request.GET.get('status', ''),
        'category_choices': CATEGORY_CHOICES,
        'status_choices': ITEM_STATUS_CHOICES,
        'querystring': query_without_page(request),
    }


# ---------------------------------------------------------------
# Public pages and authentication (Lab 1, 4, 6)
# ---------------------------------------------------------------
def home(request):
    context = {
        'lost_count': LostItem.objects.count(),
        'found_count': FoundItem.objects.count(),
        'recovered_count': (LostItem.objects.filter(status='claimed').count()),
        'user_count': User.objects.count(),
        'recent_found': visible_items(FoundItem)[:3],
    }
    return render(request, 'home.html', context)


def about(request):
    return render(request, 'about.html')


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = SignupForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        services.notify(user, 'Welcome to the AI Lost and Found Verification System!', 'system')
        messages.success(request, 'Account created. Welcome!')
        return redirect('dashboard')
    return render(request, 'signup.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('admin_dashboard' if request.user.is_staff else 'dashboard')
    form = LoginForm(request, data=request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.get_user()
        login(request, user)
        messages.success(request, f'Welcome back, {user.first_name or user.username}!')
        next_url = request.GET.get('next', '')
        if next_url.startswith('/') and not next_url.startswith('//'):
            return redirect(next_url)
        return redirect('admin_dashboard' if user.is_staff else 'dashboard')
    return render(request, 'login.html', {'form': form})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('home')


# ---------------------------------------------------------------
# User dashboard
# ---------------------------------------------------------------
@login_required
def dashboard(request):
    if request.user.is_staff:
        return redirect('admin_dashboard')
    user = request.user
    my_lost = LostItem.objects.filter(user=user)
    my_found = FoundItem.objects.filter(user=user)
    context = {
        'lost_total': my_lost.count(),
        'found_total': my_found.count(),
        'open_total': my_lost.filter(status='open').count() + my_found.filter(status='open').count(),
        'pending_requests': VerificationRequest.objects.filter(
            match__found_item__user=user, status='pending').count(),
        'recent_lost': my_lost[:5],
        'recent_found': my_found[:5],
        'top_matches': MatchResult.objects.filter(
            lost_item__user=user, match_level__in=['high', 'medium']
        ).select_related('lost_item', 'found_item')[:5],
        'recent_notifications': Notification.objects.filter(user=user)[:5],
    }
    return render(request, 'dashboard.html', context)


# ---------------------------------------------------------------
# CREATE: report lost / found items (Lab 5, 7)
# ---------------------------------------------------------------
@login_required
def report_lost(request):
    form = LostItemForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        item = form.save(commit=False)
        item.user = request.user
        item.save()
        matches = services.run_matching_for_lost(item)
        messages.success(request, 'Lost item reported. The AI matching has been run.')
        if matches:
            return redirect('match_results', pk=item.pk)
        return redirect('item_detail', kind='lost', pk=item.pk)
    return render(request, 'report_lost.html', {'form': form})


@login_required
def report_found(request):
    form = FoundItemForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        item = form.save(commit=False)
        item.user = request.user
        item.save()
        notified = services.run_matching_for_found(item)
        messages.success(
            request,
            f'Found item reported. {notified} possible owner(s) were notified.' if notified
            else 'Found item reported. Thank you for helping!')
        return redirect('item_detail', kind='found', pk=item.pk)
    return render(request, 'report_found.html', {'form': form})


# ---------------------------------------------------------------
# READ: listings, search, detail, my reports (Lab 5, 8)
# ---------------------------------------------------------------
def item_list(request, kind):
    model = KIND_MODELS.get(kind)
    if model is None:
        raise Http404
    queryset = apply_item_filters(request, visible_items(model))
    page_obj = paginate(request, queryset)
    context = {'page_obj': page_obj, 'kind': kind, 'heading': f'{kind.title()} Items',
               'total': page_obj.paginator.count}
    context.update(filter_context(request))
    return render(request, 'item_list.html', context)


def search(request):
    kind = request.GET.get('kind', 'all')
    items = []
    if kind in ('all', 'lost'):
        items += list(apply_item_filters(request, visible_items(LostItem)))
    if kind in ('all', 'found'):
        items += list(apply_item_filters(request, visible_items(FoundItem)))
    items.sort(key=lambda i: i.created_at, reverse=True)
    page_obj = paginate(request, items)
    context = {'page_obj': page_obj, 'kind': kind, 'heading': 'Search Results',
               'is_search': True, 'total': page_obj.paginator.count}
    context.update(filter_context(request))
    return render(request, 'item_list.html', context)


def item_detail(request, kind, pk):
    item = get_item_or_404(kind, pk)
    if item.review_status == 'rejected' and not can_manage(request.user, item):
        raise Http404
    context = {'item': item, 'kind': kind, 'can_manage': can_manage(request.user, item),
               'status_choices': ITEM_STATUS_CHOICES}
    if request.user.is_authenticated and kind == 'found':
        context['my_matches'] = MatchResult.objects.filter(
            found_item=item, lost_item__user=request.user).select_related('lost_item')
    if request.user.is_authenticated and kind == 'lost' and item.user_id == request.user.id:
        context['match_count'] = item.matches.count()
    return render(request, 'item_detail.html', context)


@login_required
def my_reports(request):
    kind = request.GET.get('type', 'lost')
    model = KIND_MODELS.get(kind, LostItem)
    kind = 'found' if model is FoundItem else 'lost'
    queryset = apply_item_filters(request, model.objects.filter(user=request.user))
    page_obj = paginate(request, queryset)
    context = {'page_obj': page_obj, 'kind': kind, 'heading': 'My Reports',
               'is_mine': True, 'total': page_obj.paginator.count}
    context.update(filter_context(request))
    return render(request, 'item_list.html', context)


# ---------------------------------------------------------------
# UPDATE / DELETE with ownership checks (Lab 5)
# ---------------------------------------------------------------
@login_required
def edit_item(request, kind, pk):
    item = get_item_or_404(kind, pk)
    if not can_manage(request.user, item):
        messages.error(request, 'You can only edit your own reports.')
        return redirect('item_detail', kind=kind, pk=pk)
    form_class = LostItemEditForm if kind == 'lost' else FoundItemEditForm
    old_image_name = item.image.name if item.image else ''
    form = form_class(request.POST or None, request.FILES or None, instance=item)
    if request.method == 'POST' and form.is_valid():
        updated = form.save()
        if old_image_name and (not updated.image or updated.image.name != old_image_name):
            updated.image.storage.delete(old_image_name)  # replaced photo: remove the old file
        if kind == 'lost':
            services.run_matching_for_lost(updated)
        else:
            services.run_matching_for_found(updated)
        messages.success(request, 'Report updated.')
        return redirect('item_detail', kind=kind, pk=pk)
    return render(request, 'edit_item.html', {'form': form, 'item': item, 'kind': kind})


@login_required
@require_POST
def update_item_status(request, kind, pk):
    item = get_item_or_404(kind, pk)
    if not can_manage(request.user, item):
        messages.error(request, 'You can only update your own reports.')
        return redirect('item_detail', kind=kind, pk=pk)
    new_status = request.POST.get('status')
    if new_status in dict(ITEM_STATUS_CHOICES):
        type(item).objects.filter(pk=item.pk).update(status=new_status)  # ORM update()
        messages.success(request, f'Status changed to {new_status}.')
    else:
        messages.error(request, 'Invalid status.')
    return redirect('item_detail', kind=kind, pk=pk)


@login_required
@require_POST
def delete_item(request, kind, pk):
    item = get_item_or_404(kind, pk)
    if not can_manage(request.user, item):
        messages.error(request, 'You can only delete your own reports.')
        return redirect('item_detail', kind=kind, pk=pk)
    delete_file_field(item.image)
    item.delete()
    messages.success(request, 'Report deleted.')
    return redirect('admin_manage_reports' if request.user.is_staff and request.POST.get('from') == 'admin'
                    else 'my_reports')


# ---------------------------------------------------------------
# Profile (Lab 5 and 7)
# ---------------------------------------------------------------
@login_required
def profile(request):
    profile_obj, _ = UserProfile.objects.get_or_create(user=request.user)
    user_form = UserUpdateForm(request.POST or None, instance=request.user)
    profile_form = ProfileForm(request.POST or None, request.FILES or None, instance=profile_obj)
    if request.method == 'POST' and user_form.is_valid() and profile_form.is_valid():
        old_image_name = profile_obj.profile_image.name if profile_obj.profile_image else ''
        user_form.save()
        saved = profile_form.save(commit=False)
        if profile_form.cleaned_data.get('remove_image') and not request.FILES.get('profile_image'):
            saved.profile_image = None
        saved.save()
        new_name = saved.profile_image.name if saved.profile_image else ''
        if old_image_name and old_image_name != new_name:
            saved.profile_image.storage.delete(old_image_name)
        messages.success(request, 'Profile updated.')
        return redirect('profile')
    return render(request, 'profile.html', {'user_form': user_form, 'profile_form': profile_form,
                                            'profile_obj': profile_obj})


# ---------------------------------------------------------------
# AI matching results (Lab 10, special feature)
# ---------------------------------------------------------------
@login_required
def match_results(request, pk):
    lost = get_object_or_404(LostItem, pk=pk)
    if not can_manage(request.user, lost):
        messages.error(request, 'You can only view matches for your own lost items.')
        return redirect('dashboard')
    matches = MatchResult.objects.filter(lost_item=lost).select_related('found_item').order_by('-overall_score')
    requested = dict(VerificationRequest.objects.filter(
        match__in=matches, requester=request.user).values_list('match_id', 'status'))
    page_obj = paginate(request, matches)
    for match in page_obj:
        match.request_status = requested.get(match.pk)
    return render(request, 'match_results.html', {
        'lost': lost, 'page_obj': page_obj, 'disclaimer': DISCLAIMER,
        'querystring': query_without_page(request)})


@login_required
@require_POST
def refresh_matches(request, pk):
    lost = get_object_or_404(LostItem, pk=pk)
    if not can_manage(request.user, lost):
        messages.error(request, 'You can only refresh matches for your own lost items.')
        return redirect('dashboard')
    services.run_matching_for_lost(lost)
    messages.success(request, 'AI matching re-calculated from the latest data.')
    return redirect('match_results', pk=pk)


# ---------------------------------------------------------------
# Ownership verification
# ---------------------------------------------------------------
@login_required
def verification(request, match_id):
    match = get_object_or_404(MatchResult.objects.select_related('lost_item', 'found_item'), pk=match_id)
    if match.lost_item.user_id != request.user.id:
        messages.error(request, 'Only the person who reported the lost item can request verification.')
        return redirect('dashboard')
    if match.found_item.status in ('claimed', 'closed'):
        messages.error(request, 'This found item has already been claimed or closed.')
        return redirect('match_results', pk=match.lost_item_id)
    existing = VerificationRequest.objects.filter(match=match, requester=request.user).first()
    form = VerificationForm(request.POST or None)
    if request.method == 'POST' and not existing and form.is_valid():
        req = form.save(commit=False)
        req.match = match
        req.requester = request.user
        req.save()
        services.notify(
            match.found_item.user,
            f'{request.user.username} submitted an ownership verification request for your found item '
            f'"{match.found_item.item_name}". Please review it.',
            'verification', '/verifications/')
        services.notify(request.user, 'Your verification request was submitted and is Pending.',
                        'verification', '/verifications/')
        messages.success(request, 'Verification request submitted.')
        return redirect('verification_list')
    return render(request, 'verification.html', {
        'match': match, 'form': form, 'existing': existing, 'disclaimer': DISCLAIMER})


@login_required
def verification_list(request):
    submitted = VerificationRequest.objects.filter(requester=request.user).select_related(
        'match__lost_item', 'match__found_item')
    received = VerificationRequest.objects.filter(match__found_item__user=request.user).select_related(
        'match__lost_item', 'match__found_item', 'requester')
    return render(request, 'verification_list.html', {
        'submitted': paginate(request, submitted), 'received': received})


@login_required
@require_POST
def review_verification(request, pk):
    """The finder (or an administrator) approves or rejects a request.

    Private answers are only ever visible to the requester, the finder and
    administrators. Approval is a HUMAN decision, never automatic.
    """
    req = get_object_or_404(
        VerificationRequest.objects.select_related('match__lost_item', 'match__found_item', 'requester'), pk=pk)
    found = req.match.found_item
    if not (request.user.is_staff or found.user_id == request.user.id):
        messages.error(request, 'You are not allowed to review this request.')
        return redirect('dashboard')
    form = ReviewForm(request.POST)
    if form.is_valid():
        new_status = form.cleaned_data['action']
        VerificationRequest.objects.filter(pk=req.pk).update(
            status=new_status, reviewer=request.user, reviewed_at=timezone.now(),
            reviewer_note=form.cleaned_data['note'])
        if new_status == 'approved':
            LostItem.objects.filter(pk=req.match.lost_item_id).update(status='claimed')
            FoundItem.objects.filter(pk=found.pk).update(status='claimed')
        services.notify(
            req.requester,
            f'Your verification request for "{found.item_name}" was {new_status}.',
            'verification', '/verifications/')
        messages.success(request, f'Request marked as {new_status}.')
    else:
        messages.error(request, 'Invalid review action.')
    if request.user.is_staff and request.POST.get('from') == 'admin':
        return redirect('admin_manage_verifications')
    return redirect('verification_list')


# ---------------------------------------------------------------
# Notifications and complaints
# ---------------------------------------------------------------
@login_required
def notifications(request):
    page_obj = paginate(request, Notification.objects.filter(user=request.user))
    return render(request, 'notifications.html', {'page_obj': page_obj})


@login_required
@require_POST
def notification_read(request, pk):
    Notification.objects.filter(pk=pk, user=request.user).update(is_read=True)
    target = request.POST.get('next', '')
    if target.startswith('/') and not target.startswith('//'):
        return redirect(target)
    return redirect('notifications')


@login_required
@require_POST
def notifications_mark_all_read(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    messages.success(request, 'All notifications marked as read.')
    return redirect('notifications')


@login_required
def complaint(request):
    form = ComplaintForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        obj.user = request.user
        obj.save()
        messages.success(request, 'Your complaint was sent to the administrators.')
        return redirect('complaint')
    return render(request, 'complaint.html', {
        'form': form, 'complaints': Complaint.objects.filter(user=request.user)})


# ---------------------------------------------------------------
# Administrator module (Lab 6 and 10)
# ---------------------------------------------------------------
@staff_required
def admin_dashboard(request):
    context = {
        'user_total': User.objects.count(),
        'lost_total': LostItem.objects.count(),
        'found_total': FoundItem.objects.count(),
        'pending_reports': LostItem.objects.filter(review_status='pending_review').count()
        + FoundItem.objects.filter(review_status='pending_review').count(),
        'pending_verifications': VerificationRequest.objects.filter(status='pending').count(),
        'open_complaints': Complaint.objects.filter(status='open').count(),
        'match_total': MatchResult.objects.count(),
        'high_matches': MatchResult.objects.filter(match_level='high').count(),
        'approved_verifications': VerificationRequest.objects.filter(status='approved').count(),
        'recent_lost': LostItem.objects.select_related('user')[:5],
        'recent_found': FoundItem.objects.select_related('user')[:5],
        'recent_requests': VerificationRequest.objects.select_related(
            'requester', 'match__found_item')[:5],
        'category_stats': LostItem.objects.values('category').annotate(total=Count('id')).order_by('-total'),
    }
    return render(request, 'admin_dashboard.html', context)


@staff_required
def admin_manage_users(request):
    q = request.GET.get('q', '').strip()
    users = User.objects.annotate(
        lost_count=Count('lostitems', distinct=True), found_count=Count('founditems', distinct=True),
    ).order_by('-date_joined')
    if q:
        users = users.filter(Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q))
    return render(request, 'manage_users.html', {
        'page_obj': paginate(request, users), 'q': q, 'querystring': query_without_page(request)})


@staff_required
@require_POST
def admin_toggle_user(request, pk):
    target = get_object_or_404(User, pk=pk)
    if target.pk == request.user.pk or target.is_superuser:
        messages.error(request, 'You cannot deactivate yourself or a superuser.')
    else:
        User.objects.filter(pk=target.pk).update(is_active=not target.is_active)
        messages.success(request, f'User "{target.username}" updated.')
    return redirect('admin_manage_users')


@staff_required
@require_POST
def admin_delete_user(request, pk):
    target = get_object_or_404(User, pk=pk)
    if target.pk == request.user.pk or target.is_superuser:
        messages.error(request, 'You cannot delete yourself or a superuser.')
    else:
        name = target.username
        target.delete()
        messages.success(request, f'User "{name}" and their data were deleted.')
    return redirect('admin_manage_users')


@staff_required
def admin_manage_reports(request):
    kind = request.GET.get('type', 'lost')
    model = FoundItem if kind == 'found' else LostItem
    kind = 'found' if model is FoundItem else 'lost'
    review = request.GET.get('review', '')
    queryset = apply_item_filters(request, model.objects.select_related('user'))
    if review:
        queryset = queryset.filter(review_status=review)
    context = {'page_obj': paginate(request, queryset), 'kind': kind, 'review': review,
               'review_choices': REVIEW_STATUS_CHOICES}
    context.update(filter_context(request))
    return render(request, 'manage_reports.html', context)


@staff_required
@require_POST
def admin_review_report(request, kind, pk):
    item = get_item_or_404(kind, pk)
    decision = request.POST.get('decision')
    if decision in ('approved', 'rejected'):
        type(item).objects.filter(pk=item.pk).update(review_status=decision)
        services.notify(
            item.user, f'Your report "{item.item_name}" was {decision} by an administrator.',
            'report', f'/items/{kind}/{item.pk}/')
        if decision == 'rejected':
            # a rejected report no longer takes part in matching
            MatchResult.objects.filter(**{f'{kind}_item': item}, verification_requests__isnull=True).delete()
        messages.success(request, f'Report {decision}.')
    else:
        messages.error(request, 'Invalid decision.')
    target = request.POST.get('next', '')
    if target.startswith('/') and not target.startswith('//'):
        return redirect(target)
    return redirect('admin_manage_reports')


@staff_required
def admin_manage_verifications(request):
    status = request.GET.get('status', '')
    requests_qs = VerificationRequest.objects.select_related(
        'requester', 'match__lost_item', 'match__found_item', 'reviewer')
    if status:
        requests_qs = requests_qs.filter(status=status)
    return render(request, 'manage_verifications.html', {
        'page_obj': paginate(request, requests_qs), 'status': status,
        'querystring': query_without_page(request)})


@staff_required
def admin_manage_complaints(request):
    return render(request, 'manage_complaints.html', {
        'page_obj': paginate(request, Complaint.objects.select_related('user'))})


@staff_required
@require_POST
def admin_respond_complaint(request, pk):
    obj = get_object_or_404(Complaint, pk=pk)
    form = ComplaintResponseForm(request.POST)
    if form.is_valid():
        Complaint.objects.filter(pk=obj.pk).update(
            admin_response=form.cleaned_data['admin_response'], status=form.cleaned_data['status'])
        services.notify(obj.user, f'Your complaint "{obj.subject}" was updated by an administrator.',
                        'system', '/complaint/')
        messages.success(request, 'Complaint updated.')
    return redirect('admin_manage_complaints')
