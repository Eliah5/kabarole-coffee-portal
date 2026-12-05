from decimal import Decimal

from django.contrib.auth.models import AbstractUser
from django.db import models


PAYMENT_CHANNEL_CHOICES = [
    ('AIRTEL_MONEY', 'Airtel Money'),
    ('MTN_MOBILE_MONEY', 'MTN Mobile Money'),
    ('CENTENARY_BANK', 'Centenary Bank'),
    ('STANBIC_BANK', 'Stanbic Bank'),
]

COFFEE_DELIVERY_PRODUCT_SLUGS = (
    'coffee-beans',
    'dried-coffee-with-husks',
    'ripe-coffee-cherries',
)


class User(AbstractUser):

    ROLE_CHOICES = [
        ('ADMIN', 'Administrator'),
        ('STAFF', 'Association Staff'),
        ('DATA_CLERK', 'Data Clerk'),
        ('FARMER', 'Farmer'),
    ]

    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default='FARMER'
    )

    phone_number = models.CharField(
        max_length=20,
        blank=True
    )

    membership_number = models.CharField(
        max_length=30,
        unique=True,
        null=True,
        blank=True
    )

    is_approved = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.username} ({self.role})"


class FarmerProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='farmer_profile')
    profile_photo = models.ImageField(upload_to='farmer_profiles/', blank=True)
    farm_name = models.CharField(max_length=200, blank=True)
    district = models.CharField(max_length=100, blank=True)
    sub_county = models.CharField(max_length=100, blank=True)
    village = models.CharField(max_length=100, blank=True)
    acres_under_coffee = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    coffee_variety = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Farmer Profile'
        verbose_name_plural = 'Farmer Profiles'

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username}"


class CoffeeProduct(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    image_url = models.URLField(max_length=500, blank=True)
    image_credit = models.CharField(max_length=250, blank=True)
    image_credit_url = models.URLField(max_length=500, blank=True)
    stock = models.PositiveIntegerField(default=0)
    is_available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Coffee Product'
        verbose_name_plural = 'Coffee Products'

    @property
    def price_per_tonne(self):
        return self.price * Decimal('1000')

    def __str__(self):
        return self.name


class CoffeeDelivery(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    ]

    farmer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='deliveries', limit_choices_to={'role': 'FARMER'})
    product = models.ForeignKey(CoffeeProduct, on_delete=models.SET_NULL, null=True, blank=True, related_name='deliveries')
    delivered_on = models.DateField()
    quantity_kg = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    grade = models.CharField(max_length=50, default='AA')
    price_per_kg = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    notes = models.TextField(blank=True)
    transport_fee_ugx = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    transport_paid = models.BooleanField(default=False)
    transport_payment_method = models.CharField(
        max_length=30,
        choices=PAYMENT_CHANNEL_CHOICES,
        blank=True,
    )
    transport_payment_reference = models.CharField(max_length=100, blank=True)
    transport_paid_on = models.DateField(null=True, blank=True)

    @property
    def quantity_tonnes(self):
        return self.quantity_kg / Decimal('1000')

    def save(self, *args, **kwargs):
        if self.product:
            self.price_per_kg = self.product.price
        self.total_amount = self.quantity_kg * self.price_per_kg
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.farmer.username} - {self.quantity_kg}kg"


class PaymentRecord(models.Model):
    PAYMENT_STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('PAID', 'Paid'),
        ('FAILED', 'Failed'),
    ]

    PAYMENT_METHOD_CHOICES = PAYMENT_CHANNEL_CHOICES

    farmer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='payments', limit_choices_to={'role': 'FARMER'})
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_method = models.CharField(max_length=30, choices=PAYMENT_METHOD_CHOICES, default='AIRTEL_MONEY')
    reference_number = models.CharField(max_length=100, unique=True, blank=True)
    paid_on = models.DateField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='PENDING')
    notes = models.TextField(blank=True)

    def __str__(self):
        return f"{self.farmer.username} - UGX {self.amount}"


class Announcement(models.Model):
    CATEGORY_CHOICES = [
        ('PORTAL', 'Portal update'),
        ('UGANDA', 'Uganda coffee'),
        ('INTERNATIONAL', 'International market'),
    ]

    title = models.CharField(max_length=200)
    message = models.TextField()
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='PORTAL', db_index=True)
    source_name = models.CharField(max_length=150, blank=True)
    source_url = models.URLField(max_length=500, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='announcements')
    published_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-published_at']

    def __str__(self):
        return self.title


class Meeting(models.Model):
    MEETING_TYPE_CHOICES = [
        ('IN_PERSON', 'In person'),
        ('GOOGLE_MEET', 'Google Meet'),
    ]

    title = models.CharField(max_length=200)
    scheduled_at = models.DateTimeField()
    meeting_type = models.CharField(max_length=20, choices=MEETING_TYPE_CHOICES, default='IN_PERSON')
    location = models.CharField(max_length=200, blank=True)
    meeting_url = models.URLField(max_length=500, blank=True)
    agenda = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='meetings')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class BankPaymentDetail(models.Model):
    BANK_CHOICES = [
        ('CENTENARY_BANK', 'Centenary Bank'),
        ('STANBIC_BANK', 'Stanbic Bank'),
    ]

    farmer = models.OneToOneField(User, on_delete=models.CASCADE, related_name='bank_payment_detail')
    bank_name = models.CharField(max_length=30, choices=BANK_CHOICES, default='CENTENARY_BANK')
    account_name = models.CharField(max_length=200, blank=True)
    account_number = models.CharField(max_length=50, blank=True)
    branch_name = models.CharField(max_length=100, blank=True)
    payment_reference = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.farmer.username} - {self.get_bank_name_display()}"
