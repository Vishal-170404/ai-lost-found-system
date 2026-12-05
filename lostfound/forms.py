"""Django forms with server-side validation (pairs with static/js/validation.js)."""
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import (
    Complaint, FoundItem, LostItem, UserProfile, VerificationRequest,
    ITEM_STATUS_CHOICES, phone_validator,
)

User = get_user_model()


class BootstrapMixin:
    """Adds Bootstrap 5 CSS classes to every widget."""

    def _style_fields(self):
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault('class', 'form-check-input')
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                widget.attrs.setdefault('class', 'form-select')
            else:
                widget.attrs.setdefault('class', 'form-control')


class SignupForm(BootstrapMixin, UserCreationForm):
    first_name = forms.CharField(max_length=150, label='Full name')
    email = forms.EmailField(label='Email address')
    phone = forms.CharField(max_length=16, validators=[phone_validator], label='Phone number')

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'first_name', 'email', 'phone', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data['first_name']
        if commit:
            user.save()  # the post_save signal creates the UserProfile
            UserProfile.objects.filter(user=user).update(phone=self.cleaned_data['phone'])
        return user


class LoginForm(BootstrapMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()


class ItemFormMixin(BootstrapMixin):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()
        self.fields['image'].widget.attrs['accept'] = '.jpg,.jpeg,.png,.webp'
        self.fields['image'].help_text = 'Optional. JPG, PNG or WEBP, max 5 MB. A photo improves AI matching.'
        self.fields['description'].widget.attrs['rows'] = 4

    def clean_item_name(self):
        name = self.cleaned_data['item_name'].strip()
        if not name:
            raise forms.ValidationError('Item name cannot be empty.')
        return name

    def clean_description(self):
        text = self.cleaned_data['description'].strip()
        if len(text) < 10:
            raise forms.ValidationError('Please describe the item in at least 10 characters.')
        return text


class LostItemForm(ItemFormMixin, forms.ModelForm):
    class Meta:
        model = LostItem
        fields = ['item_name', 'category', 'description', 'color', 'brand',
                  'location_lost', 'date_lost', 'image']
        widgets = {'date_lost': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}
        labels = {'location_lost': 'Where did you lose it?', 'date_lost': 'Date lost'}


class FoundItemForm(ItemFormMixin, forms.ModelForm):
    class Meta:
        model = FoundItem
        fields = ['item_name', 'category', 'description', 'color', 'brand',
                  'location_found', 'date_found', 'contact_preference', 'image']
        widgets = {'date_found': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}
        labels = {'location_found': 'Where did you find it?', 'date_found': 'Date found'}


class LostItemEditForm(LostItemForm):
    status = forms.ChoiceField(choices=ITEM_STATUS_CHOICES)

    class Meta(LostItemForm.Meta):
        fields = LostItemForm.Meta.fields + ['status']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['status'].widget.attrs['class'] = 'form-select'


class FoundItemEditForm(FoundItemForm):
    status = forms.ChoiceField(choices=ITEM_STATUS_CHOICES)

    class Meta(FoundItemForm.Meta):
        fields = FoundItemForm.Meta.fields + ['status']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['status'].widget.attrs['class'] = 'form-select'


class UserUpdateForm(BootstrapMixin, forms.ModelForm):
    first_name = forms.CharField(max_length=150, label='Full name')
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ['first_name', 'email']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('This email is used by another account.')
        return email


class ProfileForm(BootstrapMixin, forms.ModelForm):
    remove_image = forms.BooleanField(required=False, label='Remove my current profile photo')

    class Meta:
        model = UserProfile
        fields = ['phone', 'address', 'profile_image']
        widgets = {'profile_image': forms.FileInput(attrs={'accept': '.jpg,.jpeg,.png,.webp'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()
        self.fields['profile_image'].help_text = 'JPG, PNG or WEBP, max 5 MB.'


class VerificationForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = VerificationRequest
        fields = ['private_answers']
        labels = {'private_answers': 'Private identifying details'}
        widgets = {'private_answers': forms.Textarea(attrs={'rows': 6})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()

    def clean_private_answers(self):
        text = self.cleaned_data['private_answers'].strip()
        if len(text) < 20:
            raise forms.ValidationError('Please give at least 20 characters of identifying detail.')
        return text


class ReviewForm(BootstrapMixin, forms.Form):
    action = forms.ChoiceField(choices=[('approved', 'Approve'), ('rejected', 'Reject')])
    note = forms.CharField(max_length=255, required=False)


class ComplaintForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Complaint
        fields = ['subject', 'message']
        widgets = {'message': forms.Textarea(attrs={'rows': 5})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()


class ComplaintResponseForm(forms.Form):
    admin_response = forms.CharField(required=False)
    status = forms.ChoiceField(choices=Complaint.STATUS_CHOICES)
