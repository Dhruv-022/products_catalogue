import logging
import time
import uuid
from django.core.mail import EmailMultiAlternatives
from django.utils.html import escape
from .pdf_utils import generate_merged_documents_pdf, generate_supplier_pdf
from django.conf import settings
from django.core.cache import cache
from django.core.mail import EmailMessage, send_mail
from django.db.models import Prefetch
from django.http import JsonResponse
from django.shortcuts import render

from products.models import Category, SubCategory
from .forms import ContactForm, SupplierEinvoiceForm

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


def supplier_einvoice_view(request):
    if request.method == "POST":
        client_ip = get_client_ip(request)
        cache_key = f"supplier_rl_{client_ip}"
        attempts = cache.get(cache_key, 0)

        if attempts >= 3:
            logger.warning(f"Rate limit exceeded on supplier e-invoice form from IP: {client_ip}")
            return JsonResponse(
                {"status": "error", "message": "Too many submissions from your network. Please try again in 10 minutes."},
                status=429,
            )

        form = SupplierEinvoiceForm(request.POST, request.FILES)
        if not form.is_valid():
            cache.set(cache_key, attempts + 1, timeout=600)
            first_field, errors = next(iter(form.errors.items()))
            return JsonResponse(
                {"status": "error", "message": f"{first_field}: {errors[0]}"},
                status=400,
            )

        cache.set(cache_key, attempts + 1, timeout=600)
        data = form.cleaned_data
        ref_id = f"SUP-2026-{uuid.uuid4().hex[:6].upper()}"

        authority = (
            data["other_issuing_authority"]
            if data["issuing_authority"] == "Other"
            else data["issuing_authority"]
        )
        location_detail = (
            f"{data['emirate']}, United Arab Emirates"
            if data["country"] == "United Arab Emirates"
            else data["other_country"]
        )
        peppol_display = (
            "Not received yet"
            if data.get("peppol_not_received")
            else (f"0235:{data['peppol_id']}" if data.get("peppol_id") else "N/A (Overseas)")
        )

        # Plain-text fallback
        text_body = (
            f"New Supplier E-Invoicing Registration (Form SUP-01)\n"
            f"Reference ID: {ref_id}\n"
            f"Legal Name: {data['legal_name']}\n"
            f"VAT TRN: {data.get('vat_trn') or 'N/A'}\n"
            f"IBAN: {data['iban']}\n\n"
            f"Please see the attached PDF summary (Form_SUP-01_{ref_id}.pdf) and supporting documents."
        )

        # Clean HTML summary in the email body
        # Clean Light-Blue HTML summary in the email body
        html_body = f"""
        <div style="font-family: Arial, sans-serif; color: #0f172a; max-width: 640px;">
            <div style="background: #eff6ff; color: #0f172a; padding: 18px 22px; border: 1px solid #bfdbfe; border-bottom: 3px solid #2563eb; border-radius: 10px 10px 0 0;">
                <div style="font-size: 11px; letter-spacing: 1px; color: #2563eb; font-weight: bold;">AL BARAQ ELECT. WARE TR. · FORM SUP-01</div>
                <h2 style="margin: 6px 0 0; font-size: 18px; color: #0f172a;">New Supplier E-Invoicing Registration</h2>
                <div style="margin-top: 4px; font-size: 13px; color: #475569;">Reference ID: <strong style="color: #2563eb;">{escape(ref_id)}</strong></div>
            </div>
            <div style="border: 1px solid #e2e8f0; border-top: none; padding: 20px 22px; border-radius: 0 0 10px 10px; background: #ffffff;">
                <p style="margin-top: 0; font-size: 14px; color: #334155;">
                    A new supplier registration has been submitted. Two PDFs are attached below:
                    <br>1. <strong>Form_SUP-01_{escape(ref_id)}.pdf</strong> (Registration Form)
                    <br>2. <strong>Documents_SUP-01_{escape(ref_id)}.pdf</strong> (All Uploaded Supporting Documents)
                </p>
                <table style="width: 100%; border-collapse: collapse; font-size: 13.5px; margin-top: 12px;">
                    <tr style="background: #f8fafc;"><td style="padding: 8px 10px; border: 1px solid #e2e8f0; font-weight: bold; width: 38%;">Legal Name</td><td style="padding: 8px 10px; border: 1px solid #e2e8f0;">{escape(data['legal_name'])}</td></tr>
                    <tr><td style="padding: 8px 10px; border: 1px solid #e2e8f0; font-weight: bold;">VAT Status / TRN</td><td style="padding: 8px 10px; border: 1px solid #e2e8f0;">{escape(data['vat_status'])} ({escape(data.get('vat_trn') or 'N/A')})</td></tr>
                    <tr style="background: #f8fafc;"><td style="padding: 8px 10px; border: 1px solid #e2e8f0; font-weight: bold;">Peppol ID</td><td style="padding: 8px 10px; border: 1px solid #e2e8f0;">{escape(peppol_display)}</td></tr>
                    <tr><td style="padding: 8px 10px; border: 1px solid #e2e8f0; font-weight: bold;">Accounts Email</td><td style="padding: 8px 10px; border: 1px solid #e2e8f0;">{escape(data['invoice_email'])}</td></tr>
                    <tr style="background: #f8fafc;"><td style="padding: 8px 10px; border: 1px solid #e2e8f0; font-weight: bold;">Contact</td><td style="padding: 8px 10px; border: 1px solid #e2e8f0;">{escape(data['contact_name'])} ({escape(data['contact_mobile'])})</td></tr>
                    <tr><td style="padding: 8px 10px; border: 1px solid #e2e8f0; font-weight: bold;">Bank &amp; IBAN</td><td style="padding: 8px 10px; border: 1px solid #e2e8f0;">{escape(data['bank_name'])} — {escape(data['iban'])}</td></tr>
                </table>
            </div>
        </div>
        """

        try:
            form_pdf_bytes = generate_supplier_pdf(ref_id, data, authority, location_detail, peppol_display)
            docs_pdf_bytes = generate_merged_documents_pdf(ref_id, data)

            email = EmailMultiAlternatives(
                subject=f"[{ref_id}] Supplier E-Invoice Registration — {data['legal_name']}",
                body=text_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[settings.COMPANY_INBOX_EMAIL],
                reply_to=[data["invoice_email"]],
            )
            email.attach_alternative(html_body, "text/html")

            # PDF 1: Registration Form Summary
            email.attach(f"Form_SUP-01_{ref_id}.pdf", form_pdf_bytes, "application/pdf")

            # PDF 2: All Uploaded Supporting Documents Combined
            if docs_pdf_bytes:
                email.attach(f"Documents_SUP-01_{ref_id}.pdf", docs_pdf_bytes, "application/pdf")

            email.send(fail_silently=False)

            return JsonResponse({"status": "success", "reference_id": ref_id})

        except Exception as e:
            logger.error(f"Error sending supplier registration email via Brevo: {e}")
            return JsonResponse(
                {"status": "error", "message": "Could not send registration email. Please try again later."},
                status=500,
            )

    return render(
        request,
        "public/supplier_einvoice.html",
        {"form_rendered_at": time.time()},
    )

'''import logging
import time
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.db.models import Prefetch
from django.http import JsonResponse
from django.shortcuts import render

from products.models import Category, SubCategory
from .forms import ContactForm
import uuid
from django.core.mail import EmailMessage
from .forms import ContactForm, SupplierEinvoiceForm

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


def supplier_einvoice_view(request):
    if request.method == "POST":
        form = SupplierEinvoiceForm(request.POST, request.FILES)
        if not form.is_valid():
            first_field, errors = next(iter(form.errors.items()))
            return JsonResponse(
                {"status": "error", "message": f"{first_field}: {errors[0]}"},
                status=400,
            )

        data = form.cleaned_data
        ref_id = f"SUP-2026-{uuid.uuid4().hex[:6].upper()}"

        authority = (
            data["other_issuing_authority"]
            if data["issuing_authority"] == "Other"
            else data["issuing_authority"]
        )
        location_detail = (
            f"{data['emirate']}, United Arab Emirates"
            if data["country"] == "United Arab Emirates"
            else data["other_country"]
        )
        peppol_display = (
            "Not received yet"
            if data.get("peppol_not_received")
            else (f"0235:{data['peppol_id']}" if data.get("peppol_id") else "N/A (Overseas)")
        )

        body = f"""New Supplier E-Invoicing Registration (Form SUP-01)
Reference ID: {ref_id}

--- SECTION A: YOUR BUSINESS ---
Legal Name: {data['legal_name']}
Registration Document: {data['registration_doc']}
Document Number: {data['document_number']}
Issuing Authority: {authority}

--- SECTION B: TAX REGISTRATION ---
VAT Status: {data['vat_status']}
VAT TRN: {data.get('vat_trn') or 'N/A'}
TIN: {data.get('tin') or 'N/A'}

--- SECTION C: REGISTERED ADDRESS ---
Street Address: {data['street_address']}
Area & City: {data['area_city']}
Country / Emirate: {location_detail}

--- SECTION D: E-INVOICING, PAYMENT & CONTACT ---
Peppol ID: {peppol_display}
Accounts Email: {data['invoice_email']}
Contact Name: {data['contact_name']}
Contact Mobile: {data['contact_mobile']}
Bank Name: {data['bank_name']}
Account Name: {data['account_name']}
IBAN: {data['iban']}

--- SECTION E: CONFIRMATION ---
Authorized Signatory: {data['signatory_name']}
Position: {data['signatory_position']}
Date: {data['signatory_date']}
"""

        email = EmailMessage(
            subject=f"[{ref_id}] Supplier E-Invoice Registration — {data['legal_name']}",
            body=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[settings.COMPANY_INBOX_EMAIL],
            reply_to=[data["invoice_email"]],
        )

        # Attach all uploaded documents (PDF, JPG, PNG)
        for file_key in ("trn_certificate", "trade_licence", "bank_letter", "signed_confirmation"):
            uploaded = data.get(file_key)
            if uploaded:
                uploaded.seek(0)
                email.attach(uploaded.name, uploaded.read(), uploaded.content_type)

        email.send(fail_silently=False)

        return JsonResponse({"status": "success", "reference_id": ref_id})

    return render(
        request,
        "public/supplier_einvoice.html",
        {"form_rendered_at": time.time()},
    )
'''