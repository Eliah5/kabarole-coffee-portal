from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import (
    User,
    CoffeeProduct,
    FarmerProfile,
    CoffeeDelivery,
    PaymentRecord,
    Announcement,
    Meeting,
    BankPaymentDetail,
)


@admin.register(User)
class CustomUserAdmin(UserAdmin):

    fieldsets = UserAdmin.fieldsets + (
        ('Association Information', {
            'fields': ('phone_number', 'role', 'is_approved')
        }),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Association Information', {
            'fields': ('email', 'phone_number', 'role', 'is_approved')
        }),
    )

    list_display = (
        'username',
        'email',
        'phone_number',
        'role',
        'is_approved',
        'is_staff'
    )

    list_filter = ('role', 'is_approved', 'is_staff')


@admin.register(CoffeeProduct)
class CoffeeProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'price', 'stock', 'is_available')
    list_filter = ('is_available',)
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name', 'description')


@admin.register(FarmerProfile)
class FarmerProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'farm_name', 'district', 'coffee_variety')
    search_fields = ('user__username', 'farm_name', 'district')


@admin.register(CoffeeDelivery)
class CoffeeDeliveryAdmin(admin.ModelAdmin):
    list_display = ('farmer', 'product', 'delivered_on', 'quantity_kg', 'total_amount', 'transport_fee_ugx', 'transport_paid', 'status')
    list_filter = ('status', 'transport_paid', 'delivered_on')
    search_fields = ('farmer__username', 'product__name')


@admin.register(PaymentRecord)
class PaymentRecordAdmin(admin.ModelAdmin):
    list_display = ('farmer', 'amount', 'payment_method', 'status', 'paid_on')
    list_filter = ('status', 'payment_method')
    search_fields = ('farmer__username', 'reference_number')


@admin.register(BankPaymentDetail)
class BankPaymentDetailAdmin(admin.ModelAdmin):
    list_display = ('farmer', 'bank_name', 'account_name', 'account_number')
    search_fields = ('farmer__username', 'account_name', 'account_number')


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'source_name', 'created_by', 'published_at', 'is_active')
    list_filter = ('category', 'is_active')
    search_fields = ('title', 'message', 'source_name')


@admin.register(Meeting)
class MeetingAdmin(admin.ModelAdmin):
    list_display = ('title', 'meeting_type', 'scheduled_at', 'location', 'created_by')
    list_filter = ('meeting_type',)
    search_fields = ('title', 'location')