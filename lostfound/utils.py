"""Validators and small helpers (no model imports, so models.py can import this)."""
import os

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.utils import timezone

ALLOWED_IMAGE_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.webp']
MAX_IMAGE_SIZE_MB = 5


def validate_image_extension(file):
    """Accept only supported image file extensions."""
    extension = os.path.splitext(file.name)[1].lower()
    if extension not in ALLOWED_IMAGE_EXTENSIONS:
        allowed = ', '.join(ALLOWED_IMAGE_EXTENSIONS)
        raise ValidationError(f'Unsupported file type. Allowed types: {allowed}.')


def validate_image_size(file):
    """Reject images larger than MAX_IMAGE_SIZE_MB."""
    if file.size > MAX_IMAGE_SIZE_MB * 1024 * 1024:
        raise ValidationError(f'Image size must not exceed {MAX_IMAGE_SIZE_MB} MB.')


def validate_not_future(value):
    """A lost or found date cannot be in the future."""
    if value > timezone.localdate():
        raise ValidationError('The date cannot be in the future.')


def paginate(request, object_list, per_page=None):
    """Return a Page for ?page=N. Works for querysets and lists (Lab 8)."""
    per_page = per_page or settings.ITEMS_PER_PAGE
    paginator = Paginator(object_list, per_page)
    page = request.GET.get('page', 1)
    try:
        return paginator.page(page)
    except PageNotAnInteger:
        return paginator.page(1)
    except EmptyPage:
        return paginator.page(paginator.num_pages)


def query_without_page(request):
    """Current query string without 'page', so pagination keeps search/filters."""
    params = request.GET.copy()
    params.pop('page', None)
    return params.urlencode()


def delete_file_field(file_field):
    """Delete the stored file behind an ImageField (ignores missing files)."""
    if file_field and file_field.name:
        try:
            file_field.storage.delete(file_field.name)
        except OSError:
            pass
