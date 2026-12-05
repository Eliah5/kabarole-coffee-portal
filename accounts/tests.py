from io import BytesIO
import tempfile
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.forms import CoffeeDeliveryForm
from accounts.models import (
    BankPaymentDetail,
    CoffeeDelivery,
    CoffeeProduct,
    FarmerProfile,
    Meeting,
    PaymentRecord,
)
from accounts.views import generate_ai_answer


class AssistantViewTests(TestCase):
    def test_home_has_a_public_coffee_assistant_that_answers_registration_questions(self):
        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Ask the coffee information assistant')

        response = self.client.post(reverse('home'), {
            'question': 'How do I register as a farmer?',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'association reviews your membership application')

    def test_assistant_is_public_and_refuses_unrelated_questions(self):
        response = self.client.post(reverse('ai_assistant'), {
            'question': 'What is the capital of Uganda?',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'I can answer questions about coffee growing')
        self.assertNotContains(response, 'Kampala is the capital')

    def test_assistant_answers_portal_and_market_questions(self):
        portal_answer = generate_ai_answer('What is the purpose of this portal?')
        market_answer = generate_ai_answer('Where can I check international coffee prices?')

        self.assertIn('farmer profiles', portal_answer)
        self.assertIn('International Coffee Organization', market_answer)
        self.assertIn('ico.org', market_answer)

    def test_user_can_login_with_email_as_well_as_username(self):
        user = get_user_model().objects.create_user(
            username='emailuser',
            email='emailuser@example.com',
            password='StrongPass123!',
            role='FARMER',
            is_approved=True,
        )

        response = self.client.post(
            reverse('login'),
            {
                'username': 'emailuser@example.com',
                'password': 'StrongPass123!',
                'role': 'FARMER',
            }
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, '/dashboard/')
        self.assertIn('_auth_user_id', self.client.session)

    def test_login_role_must_match_the_account(self):
        get_user_model().objects.create_user(
            username='roleuser',
            email='roleuser@example.com',
            password='StrongPass123!',
            role='FARMER',
            is_approved=True,
        )

        response = self.client.post(
            reverse('login'),
            {
                'username': 'roleuser',
                'password': 'StrongPass123!',
                'role': 'DATA_CLERK',
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(response, 'This account is registered as Farmer.')


class PublicPortalContentTests(TestCase):
    def test_about_page_explains_the_portal_and_registration_process(self):
        response = self.client.get(reverse('about'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Why this portal exists')
        self.assertContains(response, 'How farmer registration works')

    def test_news_page_shows_sourced_uganda_and_international_updates(self):
        response = self.client.get(reverse('announcement_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Uganda coffee sector tour')
        self.assertContains(response, 'International Coffee Organization')
        self.assertContains(response, 'Read the original')

    def test_google_meet_example_shows_a_join_link_when_organizer_adds_one(self):
        meeting = Meeting.objects.get(
            title='Example: Coffee quality and post-harvest handling (Google Meet)',
        )
        response = self.client.get(reverse('meeting_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'organizer will share the Google Meet link')

        meeting.meeting_url = 'https://meet.google.com/abc-defg-hij'
        meeting.save()
        response = self.client.get(reverse('meeting_list'))

        self.assertContains(response, 'Join Google Meet')
        self.assertContains(response, meeting.meeting_url)


class FarmerProfilePhotoTests(TestCase):
    def setUp(self):
        self.farmer = get_user_model().objects.create_user(
            username='photofarmer',
            password='StrongPass123!',
            role='FARMER',
            is_approved=True,
        )
        self.client.force_login(self.farmer)

    def test_farmer_can_upload_and_view_their_profile_photo(self):
        image_buffer = BytesIO()
        Image.new('RGB', (16, 16), color='green').save(image_buffer, format='PNG')
        uploaded_image = SimpleUploadedFile(
            'farmer.png',
            image_buffer.getvalue(),
            content_type='image/png',
        )

        with tempfile.TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                response = self.client.post(reverse('farmer_profile'), {
                    'profile_photo': uploaded_image,
                    'farm_name': 'Green Hills Farm',
                    'district': 'Kabarole',
                    'sub_county': '',
                    'village': '',
                    'acres_under_coffee': '2.00',
                    'coffee_variety': '',
                })

                self.assertRedirects(
                    response,
                    reverse('farmer_profile'),
                    fetch_redirect_response=False,
                )
                profile = FarmerProfile.objects.get(user=self.farmer)
                self.assertTrue(profile.profile_photo)
                self.assertTrue(profile.profile_photo.storage.exists(profile.profile_photo.name))

                response = self.client.get(reverse('farmer_profile'))
                self.assertContains(response, profile.profile_photo.url)


class DashboardAnalyticsTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username='dashboardadmin',
            password='StrongPass123!',
            role='ADMIN',
            is_approved=True,
        )
        self.farmer = get_user_model().objects.create_user(
            username='dashboardfarmer',
            password='StrongPass123!',
            role='FARMER',
            is_approved=True,
        )
        self.product = CoffeeProduct.objects.create(
            name='Green coffee beans',
            slug='green-coffee-beans',
            description='Dried, unroasted coffee beans.',
            price=5000,
        )

    def test_dashboard_redirects_unauthenticated_visitors_to_portal_login(self):
        response = self.client.get(reverse('dashboard'))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('dashboard')}",
            fetch_redirect_response=False,
        )

    def test_admin_dashboard_filters_delivery_charts(self):
        CoffeeDelivery.objects.create(
            farmer=self.farmer,
            product=self.product,
            delivered_on=timezone.localdate(),
            quantity_kg=12.5,
            status='APPROVED',
        )
        CoffeeDelivery.objects.create(
            farmer=self.farmer,
            product=self.product,
            delivered_on=timezone.localdate(),
            quantity_kg=4,
            status='PENDING',
        )
        self.client.force_login(self.admin)

        response = self.client.get(reverse('dashboard'), {
            'period': 'all',
            'status': 'APPROVED',
            'product': str(self.product.pk),
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['filtered_delivery_count'], 1)
        self.assertEqual(response.context['filtered_delivery_kg'], 12.5)
        self.assertEqual(response.context['delivery_status_filter'], 'APPROVED')
        approved_trace = next(
            trace for trace in response.context['delivery_trend_chart']['data']
            if trace['name'] == 'Approved'
        )
        self.assertEqual(approved_trace['y'], [12.5])
        self.assertContains(response, 'UGX 15,000 per kg')
        self.assertContains(response, 'Dried raw coffee with husks')
        self.assertNotContains(response, 'Coffee flour')

    def test_farmer_dashboard_does_not_show_admin_analytics(self):
        self.client.force_login(self.farmer)

        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('is_admin_dashboard', response.context)
        self.assertNotContains(response, 'Delivery at a glance')

    def test_farmer_dashboard_shows_real_coffee_photos_and_rates(self):
        self.client.force_login(self.farmer)

        response = self.client.get(reverse('farmer_dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Fresh ripe coffee cherries')
        self.assertContains(response, 'UGX 2,500 per kg')
        self.assertContains(response, 'Coffee-cherries-green-coffee-tarrazu-costa-rica.jpg')
        self.assertNotContains(response, 'Photo by')

    def test_data_clerk_can_use_association_delivery_queue(self):
        data_clerk = get_user_model().objects.create_user(
            username='deliveryclerk',
            password='StrongPass123!',
            role='DATA_CLERK',
            is_approved=True,
        )
        self.client.force_login(data_clerk)

        response = self.client.get(reverse('delivery_queue'))

        self.assertEqual(response.status_code, 200)

    def test_admin_can_create_association_member_but_not_another_admin(self):
        self.client.force_login(self.admin)
        member_data = {
            'username': 'newclerk',
            'first_name': 'New',
            'last_name': 'Clerk',
            'email': 'newclerk@example.com',
            'phone_number': '0770000000',
            'role': 'DATA_CLERK',
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
        }

        response = self.client.post(reverse('create_member'), member_data)

        self.assertRedirects(response, reverse('dashboard'), fetch_redirect_response=False)
        member = get_user_model().objects.get(username='newclerk')
        self.assertEqual(member.role, 'DATA_CLERK')
        self.assertTrue(member.is_approved)

        member_data.update({
            'username': 'newadmin',
            'email': 'newadmin@example.com',
            'role': 'ADMIN',
        })
        response = self.client.post(reverse('create_member'), member_data)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username='newadmin').exists())

    def test_non_admin_cannot_create_association_members(self):
        self.client.force_login(self.farmer)

        response = self.client.post(reverse('create_member'), {
            'username': 'blockeduser',
            'first_name': 'Blocked',
            'last_name': 'User',
            'email': 'blocked@example.com',
            'phone_number': '0770000000',
            'role': 'STAFF',
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
        })

        self.assertRedirects(response, reverse('dashboard'), fetch_redirect_response=False)
        self.assertFalse(get_user_model().objects.filter(username='blockeduser').exists())


    def test_tonne_delivery_is_converted_before_calculating_farmer_payment(self):
        coffee_beans = CoffeeProduct.objects.get(slug='coffee-beans')
        form = CoffeeDeliveryForm(data={
            'product': coffee_beans.pk,
            'delivered_on': timezone.localdate().isoformat(),
            'quantity_kg': '1.25',
            'quantity_unit': 'tonnes',
            'grade': 'AA',
            'notes': '',
        })

        self.assertTrue(form.is_valid(), form.errors)
        delivery = form.save(commit=False)
        delivery.farmer = self.farmer
        delivery.save()

        self.assertEqual(delivery.quantity_kg, Decimal('1250.00'))
        self.assertEqual(delivery.quantity_tonnes, Decimal('1.25'))
        self.assertEqual(delivery.price_per_kg, Decimal('15000.00'))
        self.assertEqual(delivery.total_amount, Decimal('18750000.00'))

    def test_admin_can_record_transport_fee_and_payment_channel(self):
        delivery = CoffeeDelivery.objects.create(
            farmer=self.farmer,
            product=self.product,
            delivered_on=timezone.localdate(),
            quantity_kg=10,
        )
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse('update_delivery_transport', args=[delivery.pk]),
            {
                'transport_fee_ugx': '12000.00',
                'transport_paid': 'true',
                'transport_payment_method': 'MTN_MOBILE_MONEY',
                'transport_payment_reference': 'MTN123',
            },
        )

        self.assertRedirects(response, reverse('delivery_queue'), fetch_redirect_response=False)
        delivery.refresh_from_db()
        self.assertEqual(delivery.transport_fee_ugx, Decimal('12000.00'))
        self.assertTrue(delivery.transport_paid)
        self.assertEqual(delivery.transport_payment_method, 'MTN_MOBILE_MONEY')
        self.assertEqual(delivery.transport_payment_reference, 'MTN123')
        self.assertEqual(delivery.transport_paid_on, timezone.localdate())

    def test_only_requested_payment_channels_are_available(self):
        self.assertEqual(
            {value for value, _ in PaymentRecord.PAYMENT_METHOD_CHOICES},
            {'AIRTEL_MONEY', 'MTN_MOBILE_MONEY', 'CENTENARY_BANK', 'STANBIC_BANK'},
        )
        self.assertEqual(
            {value for value, _ in BankPaymentDetail.BANK_CHOICES},
            {'CENTENARY_BANK', 'STANBIC_BANK'},
        )
