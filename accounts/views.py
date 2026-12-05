import json
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db import models
from django.shortcuts import redirect, render, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST
from plotly import graph_objects as go
from plotly.offline import get_plotlyjs_version

from .forms import (
    AssociationMemberForm,
    BankPaymentDetailForm,
    CoffeeDeliveryForm,
    DeliveryTransportForm,
    FarmerProfileForm,
    PaymentRecordForm,
    RegisterForm,
)
from .models import (
    Announcement,
    BankPaymentDetail,
    CoffeeDelivery,
    CoffeeProduct,
    COFFEE_DELIVERY_PRODUCT_SLUGS,
    FarmerProfile,
    Meeting,
    PaymentRecord,
    User,
)

ASSOCIATION_STAFF_ROLES = {'ADMIN', 'STAFF', 'DATA_CLERK'}


def get_dashboard_background_photos():
    photos = dict(
        CoffeeProduct.objects.filter(
            slug__in=('coffee-beans', 'ripe-coffee-cherries'),
        ).values_list('slug', 'image_url')
    )
    return {
        'raw_coffee_photo': photos.get('coffee-beans', ''),
        'ripe_cherry_photo': photos.get('ripe-coffee-cherries', ''),
    }


def home(request):
    question = ''
    answer = None
    if request.method == 'POST':
        question = request.POST.get('question', '').strip()
        if not question:
            answer = 'Enter a question about coffee, the association, registration, or this portal.'
        elif len(question) > 500:
            answer = 'Please keep your question under 500 characters.'
        else:
            answer = generate_local_answer(question)

    products = CoffeeProduct.objects.filter(
        is_available=True,
        slug__in=COFFEE_DELIVERY_PRODUCT_SLUGS,
    )
    announcements = Announcement.objects.filter(is_active=True, category='PORTAL')[:3]
    coffee_news = Announcement.objects.filter(
        is_active=True,
        category__in=('UGANDA', 'INTERNATIONAL'),
    )[:3]
    hero_photos = get_dashboard_background_photos()
    return render(request, 'home.html', {
        'products': products,
        'announcements': announcements,
        'coffee_news': coffee_news,
        'question': question,
        'answer': answer,
        **hero_photos,
    })


def about(request):
    return render(request, 'about.html')


def product_list(request):
    products = CoffeeProduct.objects.filter(
        is_available=True,
        slug__in=COFFEE_DELIVERY_PRODUCT_SLUGS,
    )
    return render(request, 'products/product_list.html', {'products': products})


def product_detail(request, slug):
    product = get_object_or_404(
        CoffeeProduct,
        slug=slug,
        is_available=True,
        slug__in=COFFEE_DELIVERY_PRODUCT_SLUGS,
    )
    return render(request, 'products/product_detail.html', {'product': product})


def announcement_list(request):
    announcements = Announcement.objects.filter(
        is_active=True,
        category__in=('UGANDA', 'INTERNATIONAL'),
    ).order_by('-published_at')
    return render(request, 'announcements/announcement_list.html', {'announcements': announcements})


def meeting_list(request):
    meetings = Meeting.objects.filter(scheduled_at__gte=timezone.now()).order_by('scheduled_at')
    return render(request, 'meetings/meeting_list.html', {'meetings': meetings})


def login_view(request):
    if request.method == 'POST':
        username_input = request.POST.get('username')
        password = request.POST.get('password')
        selected_role = request.POST.get('role')

        user = None
        if selected_role not in dict(User.ROLE_CHOICES):
            messages.error(request, 'Choose the role for this account.')
        elif username_input:
            user = authenticate(request, username=username_input, password=password)
            if user is None:
                try:
                    user_obj = User.objects.get(email=username_input)
                    user = authenticate(request, username=user_obj.username, password=password)
                except User.DoesNotExist:
                    user = None

        if user is not None and user.role != selected_role:
            messages.error(request, f'This account is registered as {user.get_role_display()}. Choose that role to sign in.')
        elif user is not None:
            login(request, user)
            return redirect('dashboard')
        elif selected_role in dict(User.ROLE_CHOICES):
            messages.error(request, 'Invalid username or password.')

    return render(request, 'accounts/login.html', {
        'role_choices': User.ROLE_CHOICES,
        'selected_role': request.POST.get('role', '') if request.method == 'POST' else '',
        'username_input': request.POST.get('username', '') if request.method == 'POST' else '',
    })


def register_view(request):
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.role = 'FARMER'
            user.is_approved = False
            user.save()
            login(request, user)
            messages.success(request, 'Registration submitted. Your account is awaiting approval by the association.')
            return redirect('dashboard')
    else:
        form = RegisterForm()

    return render(request, 'accounts/register.html', {'form': form})


@login_required
def dashboard(request):
    pending_farmers = User.objects.filter(role='FARMER', is_approved=False).count()
    farmer_count = User.objects.filter(role='FARMER').count()
    delivery_count = CoffeeDelivery.objects.count()
    payment_total = PaymentRecord.objects.filter(status='PAID').aggregate(total=models.Sum('amount'))['total'] or 0
    meeting_count = Meeting.objects.count()
    announcements = Announcement.objects.filter(
        is_active=True,
        category='PORTAL',
    )[:5]
    coffee_news = Announcement.objects.filter(
        is_active=True,
        category__in=('UGANDA', 'INTERNATIONAL'),
    )[:3]
    upcoming_meetings = Meeting.objects.filter(
        scheduled_at__gte=timezone.now(),
    ).order_by('scheduled_at')[:3]
    profile = FarmerProfile.objects.filter(user=request.user).first()

    context = {
        'user': request.user,
        'profile': profile,
        'pending_farmers': pending_farmers,
        'farmer_count': farmer_count,
        'delivery_count': delivery_count,
        'payment_total': payment_total,
        'meeting_count': meeting_count,
        'announcements': announcements,
        'coffee_news': coffee_news,
        'upcoming_meetings': upcoming_meetings,
        **get_dashboard_background_photos(),
    }

    if request.user.role in ASSOCIATION_STAFF_ROLES:
        period = request.GET.get('period', '30')
        if period not in {'7', '30', '90', '365', 'all'}:
            period = '30'

        status = request.GET.get('status', 'ALL').upper()
        valid_statuses = {value for value, _ in CoffeeDelivery.STATUS_CHOICES}
        if status != 'ALL' and status not in valid_statuses:
            status = 'ALL'

        products = CoffeeProduct.objects.order_by('name')
        product_param = request.GET.get('product', '')
        selected_product = None
        if product_param.isdecimal() and len(product_param) <= 18:
            selected_product = products.filter(pk=product_param).first()

        deliveries = CoffeeDelivery.objects.all()
        if period != 'all':
            start_date = timezone.localdate() - timedelta(days=int(period) - 1)
            deliveries = deliveries.filter(delivered_on__gte=start_date)
        if status != 'ALL':
            deliveries = deliveries.filter(status=status)
        if selected_product:
            deliveries = deliveries.filter(product=selected_product)

        daily_totals = list(
            deliveries.values('delivered_on', 'status')
            .annotate(quantity=models.Sum('quantity_kg'))
            .order_by('delivered_on', 'status')
        )
        status_totals = list(
            deliveries.values('status')
            .annotate(delivery_count=models.Count('id'))
            .order_by('status')
        )
        product_totals = list(
            deliveries.values('product__name')
            .annotate(quantity=models.Sum('quantity_kg'))
            .order_by('-quantity', 'product__name')[:8]
        )

        status_labels = dict(CoffeeDelivery.STATUS_CHOICES)
        status_colors = {
            'PENDING': '#b47b38',
            'APPROVED': '#547553',
            'REJECTED': '#a35f4f',
        }
        trend_chart = go.Figure()
        for status_value, status_label in CoffeeDelivery.STATUS_CHOICES:
            points = [row for row in daily_totals if row['status'] == status_value]
            trend_chart.add_trace(go.Scatter(
                x=[row['delivered_on'].isoformat() for row in points],
                y=[float(row['quantity'] or 0) for row in points],
                mode='lines+markers',
                name=status_label,
                line={'color': status_colors[status_value], 'width': 2.5},
                marker={'size': 7},
                hovertemplate='%{x|%b %d, %Y}<br>%{y:.1f} kg<extra>%{fullData.name}</extra>',
            ))
        trend_chart.update_layout(
            margin={'l': 48, 'r': 18, 't': 12, 'b': 42},
            paper_bgcolor='#ffffff',
            plot_bgcolor='#ffffff',
            font={'family': 'Arial, sans-serif', 'color': '#354638'},
            legend={'orientation': 'h', 'y': 1.15, 'x': 0},
            xaxis={'title': '', 'showgrid': False, 'type': 'date'},
            yaxis={'title': 'Coffee delivered (kg)', 'gridcolor': '#e8ede6', 'rangemode': 'tozero'},
            hovermode='x unified',
        )

        status_chart = go.Figure()
        if status_totals:
            status_chart.add_trace(go.Pie(
                labels=[status_labels[row['status']] for row in status_totals],
                values=[row['delivery_count'] for row in status_totals],
                hole=0.62,
                sort=False,
                marker={
                    'colors': [status_colors[row['status']] for row in status_totals],
                    'line': {'color': '#ffffff', 'width': 3},
                },
                textinfo='label+percent',
                hovertemplate='%{label}: %{value} deliveries<extra></extra>',
            ))
        status_chart.update_layout(
            margin={'l': 12, 'r': 12, 't': 12, 'b': 12},
            paper_bgcolor='#ffffff',
            font={'family': 'Arial, sans-serif', 'color': '#354638'},
            showlegend=False,
        )

        product_chart = go.Figure()
        if product_totals:
            product_chart.add_trace(go.Bar(
                x=[row['product__name'] or 'Unspecified product' for row in product_totals],
                y=[float(row['quantity'] or 0) for row in product_totals],
                marker={'color': '#66805f', 'line': {'color': '#4d6748', 'width': 1}},
                hovertemplate='%{x}<br>%{y:.1f} kg<extra></extra>',
            ))
        product_chart.update_layout(
            margin={'l': 48, 'r': 18, 't': 12, 'b': 72},
            paper_bgcolor='#ffffff',
            plot_bgcolor='#ffffff',
            font={'family': 'Arial, sans-serif', 'color': '#354638'},
            xaxis={'title': '', 'showgrid': False, 'tickangle': -20},
            yaxis={'title': 'Coffee delivered (kg)', 'gridcolor': '#e8ede6', 'rangemode': 'tozero'},
        )

        if not daily_totals:
            for figure in (trend_chart, status_chart, product_chart):
                figure.add_annotation(
                    text='No deliveries match these filters yet.',
                    x=0.5,
                    y=0.5,
                    xref='paper',
                    yref='paper',
                    showarrow=False,
                    font={'color': '#69776a', 'size': 14},
                )

        analytics = deliveries.aggregate(
            delivery_count=models.Count('id'),
            total_quantity=models.Sum('quantity_kg'),
        )
        context.update({
            'is_admin_dashboard': True,
            'period': period,
            'delivery_status_filter': status,
            'selected_product_id': str(selected_product.pk) if selected_product else '',
            'dashboard_products': products,
            'filtered_delivery_count': analytics['delivery_count'],
            'filtered_delivery_kg': analytics['total_quantity'] or 0,
            'filtered_delivery_tonnes': (analytics['total_quantity'] or 0) / 1000,
            'delivery_trend_chart': json.loads(trend_chart.to_json()),
            'delivery_status_chart': json.loads(status_chart.to_json()),
            'delivery_product_chart': json.loads(product_chart.to_json()),
            'plotlyjs_version': get_plotlyjs_version(),
            'featured_products': products.filter(
                slug__in=COFFEE_DELIVERY_PRODUCT_SLUGS,
                is_available=True,
            ).order_by('price'),
        })

    return render(request, 'dashboard.html', context)


@login_required
def farmer_dashboard(request):
    profile = FarmerProfile.objects.filter(user=request.user).first()
    deliveries = CoffeeDelivery.objects.filter(farmer=request.user).order_by('-delivered_on')[:5]
    payments = PaymentRecord.objects.filter(farmer=request.user).order_by('-paid_on')[:5]
    announcements = Announcement.objects.filter(
        is_active=True,
        category='PORTAL',
    ).order_by('-published_at')[:3]
    coffee_news = Announcement.objects.filter(
        is_active=True,
        category__in=('UGANDA', 'INTERNATIONAL'),
    ).order_by('-published_at')[:3]
    farmer_coffee_products = CoffeeProduct.objects.filter(
        slug__in=COFFEE_DELIVERY_PRODUCT_SLUGS,
        is_available=True,
    ).order_by('price')
    return render(request, 'dashboard_farmer.html', {
        'user': request.user,
        'profile': profile,
        'deliveries': deliveries,
        'payments': payments,
        'announcements': announcements,
        'coffee_news': coffee_news,
        'farmer_coffee_products': farmer_coffee_products,
        **get_dashboard_background_photos(),
    })


@login_required
def farmer_profile(request):
    profile, created = FarmerProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        form = FarmerProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, 'Farmer profile saved successfully.')
            return redirect('farmer_profile')
    else:
        form = FarmerProfileForm(instance=profile)
    return render(request, 'profiles/farmer_profile.html', {
        'form': form,
        'profile': profile,
    })


@login_required
def add_delivery(request):
    if request.method == 'POST':
        form = CoffeeDeliveryForm(request.POST)
        if form.is_valid():
            delivery = form.save(commit=False)
            delivery.farmer = request.user
            delivery.save()
            messages.success(request, 'Coffee delivery recorded successfully.')
            return redirect('dashboard')
    else:
        form = CoffeeDeliveryForm()
    product_rates = CoffeeProduct.objects.filter(
        slug__in=COFFEE_DELIVERY_PRODUCT_SLUGS,
        is_available=True,
    ).order_by('price')
    return render(request, 'deliveries/add_delivery.html', {
        'form': form,
        'product_rates': product_rates,
    })


@login_required
def add_payment(request):
    if request.method == 'POST':
        form = PaymentRecordForm(request.POST)
        if form.is_valid():
            payment = form.save(commit=False)
            payment.farmer = request.user
            payment.save()
            messages.success(request, 'Payment recorded successfully.')
            return redirect('dashboard')
    else:
        form = PaymentRecordForm()
    return render(request, 'payments/add_payment.html', {'form': form})


@login_required
def bank_payment_details(request):
    detail, created = BankPaymentDetail.objects.get_or_create(farmer=request.user)
    if request.method == 'POST':
        form = BankPaymentDetailForm(request.POST, instance=detail)
        if form.is_valid():
            form.save()
            messages.success(request, 'Bank payment details saved successfully.')
            return redirect('bank_payment_details')
    else:
        form = BankPaymentDetailForm(instance=detail)
    return render(request, 'payments/bank_payment_details.html', {'form': form})


@login_required
def pending_farmers(request):
    if request.user.role not in ASSOCIATION_STAFF_ROLES:
        messages.error(request, 'You do not have access to this page.')
        return redirect('dashboard')

    farmers = User.objects.filter(role='FARMER').order_by('username')
    return render(request, 'admin/pending_farmers.html', {'farmers': farmers})


@login_required
def create_member(request):
    if request.user.role != 'ADMIN':
        messages.error(request, 'Only administrators can create association members.')
        return redirect('dashboard')

    if request.method == 'POST':
        form = AssociationMemberForm(request.POST)
        if form.is_valid():
            member = form.save()
            messages.success(request, f'{member.get_full_name() or member.username} was added as {member.get_role_display()}.')
            return redirect('dashboard')
    else:
        form = AssociationMemberForm()

    return render(request, 'admin/create_member.html', {'form': form})


@login_required
def approve_farmer(request, user_id):
    if request.user.role not in ASSOCIATION_STAFF_ROLES:
        messages.error(request, 'You do not have access to this action.')
        return redirect('dashboard')

    farmer = get_object_or_404(User, id=user_id, role='FARMER')
    farmer.is_approved = True
    farmer.save()
    messages.success(request, f'{farmer.username} has been approved.')
    return redirect('pending_farmers')


@login_required
def delivery_queue(request):
    if request.user.role not in ASSOCIATION_STAFF_ROLES:
        messages.error(request, 'You do not have access to this page.')
        return redirect('dashboard')

    deliveries = CoffeeDelivery.objects.select_related('farmer', 'product').order_by('-delivered_on')
    return render(request, 'admin/delivery_queue.html', {
        'deliveries': deliveries,
        'payment_method_choices': PaymentRecord.PAYMENT_METHOD_CHOICES,
    })


@login_required
def payment_queue(request):
    if request.user.role not in ASSOCIATION_STAFF_ROLES:
        messages.error(request, 'You do not have access to this page.')
        return redirect('dashboard')

    payments = PaymentRecord.objects.select_related('farmer').order_by('-paid_on')
    return render(request, 'admin/payment_queue.html', {'payments': payments})


@login_required
def approved_farmers(request):
    if request.user.role not in ASSOCIATION_STAFF_ROLES:
        messages.error(request, 'You do not have access to this page.')
        return redirect('dashboard')

    farmers = User.objects.filter(role='FARMER', is_approved=True).order_by('username')
    return render(request, 'admin/approved_farmers.html', {'farmers': farmers})


@login_required
def reports(request):
    if request.user.role not in ASSOCIATION_STAFF_ROLES:
        messages.error(request, 'You do not have access to this page.')
        return redirect('dashboard')

    total_farmers = User.objects.filter(role='FARMER', is_approved=True).count()
    total_deliveries = CoffeeDelivery.objects.filter(status='APPROVED').count()
    total_delivery_kg = CoffeeDelivery.objects.filter(status='APPROVED').aggregate(total=models.Sum('quantity_kg'))['total'] or 0
    total_paid = PaymentRecord.objects.filter(status='PAID').aggregate(total=models.Sum('amount'))['total'] or 0
    total_pending = PaymentRecord.objects.filter(status='PENDING').aggregate(total=models.Sum('amount'))['total'] or 0
    transport_paid = CoffeeDelivery.objects.filter(transport_paid=True).aggregate(total=models.Sum('transport_fee_ugx'))['total'] or 0
    transport_pending = CoffeeDelivery.objects.filter(
        transport_paid=False,
        transport_fee_ugx__gt=0,
    ).aggregate(total=models.Sum('transport_fee_ugx'))['total'] or 0

    context = {
        'total_farmers': total_farmers,
        'total_deliveries': total_deliveries,
        'total_delivery_kg': total_delivery_kg,
        'total_delivery_tonnes': total_delivery_kg / 1000,
        'total_paid': total_paid,
        'total_pending': total_pending,
        'transport_paid': transport_paid,
        'transport_pending': transport_pending,
    }
    return render(request, 'admin/reports.html', context)


@login_required
def update_delivery_status(request, delivery_id, status):
    if request.user.role not in ASSOCIATION_STAFF_ROLES:
        messages.error(request, 'You do not have access to this action.')
        return redirect('dashboard')

    delivery = get_object_or_404(CoffeeDelivery, id=delivery_id)
    delivery.status = status.upper()
    delivery.save()
    messages.success(request, f'Delivery for {delivery.farmer.username} updated to {delivery.status}.')
    return redirect('delivery_queue')


@login_required
@require_POST
def update_delivery_transport(request, delivery_id):
    if request.user.role not in ASSOCIATION_STAFF_ROLES:
        messages.error(request, 'You do not have access to this action.')
        return redirect('dashboard')

    delivery = get_object_or_404(CoffeeDelivery, id=delivery_id)
    was_paid = delivery.transport_paid
    form = DeliveryTransportForm(request.POST, instance=delivery)
    if form.is_valid():
        delivery = form.save(commit=False)
        if delivery.transport_paid and not was_paid:
            delivery.transport_paid_on = timezone.localdate()
        elif not delivery.transport_paid:
            delivery.transport_paid_on = None
        delivery.save()
        messages.success(request, f'Transport reimbursement for {delivery.farmer.username} was updated.')
    else:
        messages.error(request, form.errors.as_text())
    return redirect('delivery_queue')


@login_required
def update_payment_status(request, payment_id, status):
    if request.user.role not in ASSOCIATION_STAFF_ROLES:
        messages.error(request, 'You do not have access to this action.')
        return redirect('dashboard')

    payment = get_object_or_404(PaymentRecord, id=payment_id)
    payment.status = status.upper()
    payment.save()
    messages.success(request, f'Payment for {payment.farmer.username} updated to {payment.status}.')
    return redirect('payment_queue')


def generate_local_answer(question):
    q = question.casefold()
    if any(term in q for term in ('register', 'registration', 'sign up', 'join as', 'create account')):
        return (
            'To register, choose Register, complete your name and contact details, and create a password. '
            'Submit the form, then the association reviews your membership application. Keep your phone '
            'and email details accurate so staff can contact you.'
        )
    if any(term in q for term in ('profile photo', 'profile picture', 'upload a photo', 'upload my photo')):
        return (
            'Sign in, open My Profile, choose a profile photo under 5 MB, and save your profile. '
            'Use a clear image in a supported format such as JPG, PNG, or WebP.'
        )
    if 'meeting' in q or 'google meet' in q:
        return (
            'Open Meetings to see upcoming dates, agendas, and venues. For an online event, use the '
            'Google Meet link on its meeting card; if no link is shown yet, the organizer will share it '
            'before the meeting.'
        )
    if any(term in q for term in (
        'about us',
        'about the association',
        'who are you',
        'who is the association',
        'purpose',
        'essence',
        'benefit',
        'why this portal',
        'what does this portal',
        'what is this portal',
        'how does this portal',
        'tell me about the portal',
        'what can i do here',
        'portal',
    )):
        return (
            'The Kabarole Coffee Portal connects farmers and association staff. It brings farmer profiles, '
            'coffee delivery records, payment information, announcements, meetings, and coffee resources '
            'together in one place to make association services easier to access and records clearer.'
        )
    if any(term in q for term in ('price', 'market', 'export', 'international', 'world market')):
        return (
            'Coffee market prices change with supply, demand, quality, exchange rates, and shipping. '
            'For current information, read the Uganda Coffee Development Authority updates at '
            'ugandacoffee.go.ug and International Coffee Organization reports at ico.org. '
            "The portal dashboard shows the association's current listed farmer delivery rates."
        )
    if any(term in q for term in ('water', 'irrigation')):
        return 'Keep soil moisture steady during flowering and berry formation. Avoid water stress and ensure good drainage to protect coffee roots.'
    if any(term in q for term in ('pest', 'disease', 'leaf')):
        return 'Inspect coffee plants regularly for pests and disease. Remove affected material, improve airflow, and ask an agricultural extension officer before applying controls.'
    if any(term in q for term in ('harvest', 'pick', 'mature', 'ripe')):
        return 'Harvest ripe cherries at the correct stage. Select mature fruit and avoid mixing underripe or overripe cherries to help maintain quality.'
    if any(term in q for term in ('dry', 'drying', 'processing')):
        return 'Dry coffee on a clean surface, turn it regularly, and protect it from rain and ground moisture. Even drying and clean storage help prevent defects and mould.'
    if any(term in q for term in ('soil', 'fertilizer', 'nutrient')):
        return 'Use soil-test guidance where available. Compost, mulch, and balanced nutrients can support soil health; ask a local extension officer for advice suited to your farm.'
    if any(term in q for term in ('coffee', 'bean', 'berry', 'roast', 'brew', 'arabica', 'robusta', 'farm', 'yield', 'delivery', 'payment')):
        return 'Coffee quality and value depend on variety, farm care, harvesting, processing, drying, and storage. Keep delivery weights and payment references for your records.'
    return (
        'I can answer questions about coffee growing and quality, Uganda and international coffee markets, '
        'the association, registration, meetings, and how to use this portal. Try asking about harvesting, '
        'coffee prices, or how to register.'
    )


def generate_ai_answer(question):
    return generate_local_answer(question)


def ai_assistant(request):
    answer = None
    question = ''

    if request.method == 'POST':
        question = request.POST.get('question', '').strip()
        if not question:
            answer = 'Enter a question about coffee, the association, registration, or this portal.'
        elif len(question) > 500:
            answer = 'Please keep your question under 500 characters.'
        else:
            answer = generate_ai_answer(question)

    return render(request, 'assistant/ai_assistant.html', {'question': question, 'answer': answer})


@login_required
def payment_statement(request):
    deliveries = CoffeeDelivery.objects.filter(farmer=request.user).order_by('-delivered_on')
    payments = PaymentRecord.objects.filter(farmer=request.user).order_by('-paid_on')
    approved_deliveries = deliveries.filter(status='APPROVED')
    total_delivery_kg = approved_deliveries.aggregate(total=models.Sum('quantity_kg'))['total'] or 0
    total_delivery_value = approved_deliveries.aggregate(total=models.Sum('total_amount'))['total'] or 0
    total_paid = payments.filter(status='PAID').aggregate(total=models.Sum('amount'))['total'] or 0
    total_pending = payments.filter(status='PENDING').aggregate(total=models.Sum('amount'))['total'] or 0
    balance = total_delivery_value - (total_paid or 0)
    transport_paid = deliveries.filter(transport_paid=True).aggregate(total=models.Sum('transport_fee_ugx'))['total'] or 0
    transport_pending = deliveries.filter(
        transport_paid=False,
        transport_fee_ugx__gt=0,
    ).aggregate(total=models.Sum('transport_fee_ugx'))['total'] or 0
    total_delivery_tonnes = total_delivery_kg / 1000

    return render(request, 'payments/payment_statement.html', {
        'deliveries': deliveries,
        'payments': payments,
        'total_delivery_kg': total_delivery_kg,
        'total_delivery_tonnes': total_delivery_tonnes,
        'total_delivery_value': total_delivery_value,
        'total_paid': total_paid,
        'total_pending': total_pending,
        'balance': balance,
        'transport_paid': transport_paid,
        'transport_pending': transport_pending,
    })


def logout_view(request):
    logout(request)
    return redirect('home')
