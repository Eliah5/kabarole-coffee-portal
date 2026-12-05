from decimal import Decimal

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import (
    COFFEE_DELIVERY_PRODUCT_SLUGS,
    BankPaymentDetail,
    CoffeeDelivery,
    CoffeeProduct,
    FarmerProfile,
    PaymentRecord,
)

User = get_user_model()


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)
    first_name = forms.CharField(max_length=30, required=True)
    last_name = forms.CharField(max_length=30, required=True)
    phone_number = forms.CharField(max_length=20, required=True)

    class Meta:
        model = User
        fields = (
            'username',
            'first_name',
            'last_name',
            'email',
            'phone_number',
            'password1',
            'password2',
        )

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.phone_number = self.cleaned_data['phone_number']
        if commit:
            user.save()
        return user


class AssociationMemberForm(UserCreationForm):
    email = forms.EmailField(required=True)
    phone_number = forms.CharField(max_length=20, required=True)
    role = forms.ChoiceField(
        choices=tuple(choice for choice in User.ROLE_CHOICES if choice[0] != 'ADMIN'),
        label='Member role',
    )

    class Meta:
        model = User
        fields = (
            'username',
            'first_name',
            'last_name',
            'email',
            'phone_number',
            'role',
            'password1',
            'password2',
        )

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.phone_number = self.cleaned_data['phone_number']
        user.role = self.cleaned_data['role']
        user.is_approved = True
        if commit:
            user.save()
        return user


class FarmerProfileForm(forms.ModelForm):
    class Meta:
        model = FarmerProfile
        fields = (
            'profile_photo',
            'farm_name',
            'district',
            'sub_county',
            'village',
            'acres_under_coffee',
            'coffee_variety',
        )
        widgets = {
            'profile_photo': forms.ClearableFileInput(attrs={'accept': 'image/*'}),
        }

    def clean_profile_photo(self):
        photo = self.cleaned_data.get('profile_photo')
        if photo and photo != self.instance.profile_photo and photo.size > 5 * 1024 * 1024:
            raise forms.ValidationError('Choose an image smaller than 5 MB.')
        return photo


class CoffeeDeliveryForm(forms.ModelForm):
    quantity_unit = forms.ChoiceField(
        choices=(('kg', 'Kilograms (kg)'), ('tonnes', 'Tonnes (t)')),
        initial='kg',
        label='Unit',
    )

    class Meta:
        model = CoffeeDelivery
        fields = (
            'product',
            'delivered_on',
            'quantity_kg',
            'grade',
            'notes',
        )
        labels = {
            'product': 'Coffee type',
            'quantity_kg': 'Quantity',
        }
        widgets = {
            'delivered_on': forms.DateInput(attrs={'type': 'date'}),
            'quantity_kg': forms.NumberInput(attrs={'min': '0.01', 'step': '0.01'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['product'].queryset = CoffeeProduct.objects.filter(
            slug__in=COFFEE_DELIVERY_PRODUCT_SLUGS,
            is_available=True,
        )
        self.fields['product'].required = True
        self.order_fields((
            'product',
            'delivered_on',
            'quantity_kg',
            'quantity_unit',
            'grade',
            'notes',
        ))

    def clean(self):
        cleaned_data = super().clean()
        quantity = cleaned_data.get('quantity_kg')
        if quantity is not None and cleaned_data.get('quantity_unit') == 'tonnes':
            quantity_kg = quantity * Decimal('1000')
            if quantity_kg > Decimal('99999999.99'):
                self.add_error('quantity_kg', 'The converted weight is too large.')
            else:
                cleaned_data['quantity_kg'] = quantity_kg
        return cleaned_data


class DeliveryTransportForm(forms.ModelForm):
    class Meta:
        model = CoffeeDelivery
        fields = (
            'transport_fee_ugx',
            'transport_paid',
            'transport_payment_method',
            'transport_payment_reference',
        )
        labels = {
            'transport_fee_ugx': 'Transport fee (UGX)',
            'transport_paid': 'Paid',
            'transport_payment_method': 'Payment channel',
            'transport_payment_reference': 'Payment reference',
        }
        widgets = {
            'transport_fee_ugx': forms.NumberInput(attrs={'min': '0', 'step': '100'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        fee = cleaned_data.get('transport_fee_ugx') or Decimal('0')
        paid = cleaned_data.get('transport_paid')
        method = cleaned_data.get('transport_payment_method')

        if paid and fee <= 0:
            self.add_error('transport_fee_ugx', 'Enter a transport fee before marking it paid.')
        if paid and not method:
            self.add_error('transport_payment_method', 'Choose the channel used to pay the farmer.')
        if not paid:
            cleaned_data['transport_payment_method'] = ''
            cleaned_data['transport_payment_reference'] = ''
        return cleaned_data


class PaymentRecordForm(forms.ModelForm):
    class Meta:
        model = PaymentRecord
        fields = (
            'amount',
            'payment_method',
            'reference_number',
            'notes',
        )
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 3}),
        }


class BankPaymentDetailForm(forms.ModelForm):
    class Meta:
        model = BankPaymentDetail
        fields = (
            'bank_name',
            'account_name',
            'account_number',
            'branch_name',
            'payment_reference',
        )
