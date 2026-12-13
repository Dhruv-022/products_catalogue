import logging
import time
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.db.models import Prefetch
from django.http import JsonResponse
from django.shortcuts import render

from products.models import Category, SubCategory
from .forms import ContactForm

logger = logging.getLogger(__name__)


def home(request):
    return render(request, "public/home.html")


def about(request):
    return render(request, "public/about.html")


def products(request):
    active_subcategories = (
        SubCategory.objects
        .filter(is_active=True)
        .prefetch_related("brands")
        .order_by("display_order", "name")
    )

    categories = (
        Category.objects
        .filter(is_active=True)
        .prefetch_related(
            Prefetch(
                "subcategories",
                queryset=active_subcategories,
            )
        )
        .order_by("display_order", "name")
    )

    return render(
        request,
        "public/products.html",
        {"categories": categories},
    )


def get_client_ip(request):
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def contact(request):
    if request.method == "POST":
        # Rate limit: max 3 submissions per IP every 10 minutes (600s)
        client_ip = get_client_ip(request)
        cache_key = f"contact_rl_{client_ip}"
        attempts = cache.get(cache_key, 0)

        if attempts >= 3:
            logger.warning(f"Rate limit exceeded on contact form from IP: {client_ip}")
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                return JsonResponse(
                    {"status": "error", "message": "Too many enquiries sent. Please try again in 10 minutes."},
                    status=429,
                )
            return render(
                request,
                "public/contact.html",
                {"form": ContactForm(), "form_rendered_at": time.time()},
                status=429,
            )

        form = ContactForm(request.POST)
        if form.is_valid():
            cache.set(cache_key, attempts + 1, timeout=600)

            name = form.cleaned_data["name"]
            email = form.cleaned_data["email"]
            phone = form.cleaned_data.get("phone", "Not provided")
            subject = form.cleaned_data["subject"]
            message = form.cleaned_data["message"]

            email_subject = f"[Website Enquiry] {subject}"
            email_body = (
                f"New customer enquiry received from Al Baraq website:\n\n"
                f"Name: {name}\n"
                f"Email: {email}\n"
                f"Phone: {phone}\n"
                f"Subject: {subject}\n\n"
                f"Message:\n{message}"
            )

            try:
                send_mail(
                    subject=email_subject,
                    message=email_body,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[settings.COMPANY_INBOX_EMAIL],
                    fail_silently=False,
                )

                if request.headers.get("x-requested-with") == "XMLHttpRequest":
                    return JsonResponse(
                        {"status": "success", "message": "Thank you! Your enquiry has been sent successfully."}
                    )

                return render(
                    request,
                    "public/contact.html",
                    {"form": ContactForm(), "success": True, "form_rendered_at": time.time()},
                )

            except Exception as e:
                logger.error(f"Error sending email via Brevo: {e}")
                if request.headers.get("x-requested-with") == "XMLHttpRequest":
                    return JsonResponse(
                        {"status": "error", "message": "Could not send email. Please try again later."},
                        status=500,
                    )
        else:
            cache.set(cache_key, attempts + 1, timeout=600)
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                return JsonResponse({"status": "error", "errors": form.errors}, status=400)

    return render(
        request,
        "public/contact.html",
        {"form": ContactForm(), "form_rendered_at": time.time()},
    )

def supplier_einvoice(request):
    if request.method == "POST":
        client_ip = get_client_ip(request)
        cache_key = f"supplier_einvoice_rl_{client_ip}"
        attempts = cache.get(cache_key, 0)

        if attempts >= 5:
            logger.warning(f"Rate limit exceeded on supplier e-invoice form from IP: {client_ip}")
            return JsonResponse(
                {"status": "error", "message": "Too many submissions. Please try again in 10 minutes."},
                status=429,
            )

        # Honeypot check
        if request.POST.get("leave_blank_hp"):
            return JsonResponse({"status": "success", "reference_id": "SUP-2026-0000"})

        cache.set(cache_key, attempts + 1, timeout=600)

        # Temporary response until SupplierRegistration model & Brevo email are wired
        return JsonResponse({
            "status": "success",
            "reference_id": "SUP-2026-TEST",
            "message": "Supplier details received.",
        })

    return render(
        request,
        "public/supplier_einvoice.html",
        {"form_rendered_at": time.time()},
    )