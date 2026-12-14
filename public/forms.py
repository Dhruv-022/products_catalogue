import re
import time
from django import forms


class ContactForm(forms.Form):
    name = forms.CharField(max_length=150)
    email = forms.EmailField()
    phone = forms.CharField(max_length=30, required=False)
    subject = forms.CharField(max_length=200)
    message = forms.CharField(widget=forms.Textarea)

    # Honeypot field for bot protection
    website_hp = forms.CharField(required=False, widget=forms.HiddenInput)

    # Timestamp check to block instant bot POST requests
    form_rendered_at = forms.FloatField(required=True, widget=forms.HiddenInput)

    def clean_website_hp(self):
        hp_value = self.cleaned_data.get("website_hp")
        if hp_value:
            raise forms.ValidationError("Spam bot detected.")
        return hp_value

    def clean_form_rendered_at(self):
        rendered_at = self.cleaned_data.get("form_rendered_at")
        if rendered_at is None:
            raise forms.ValidationError("Invalid form submission.")

        elapsed = time.time() - rendered_at
        if elapsed < 3.0:
            raise forms.ValidationError("Form submitted too quickly.")
        if elapsed > 86400:
            raise forms.ValidationError("Form session expired. Please refresh and try again.")
        return rendered_at


class SupplierEinvoiceForm(forms.Form):
    ALLOWED_CONTENT_TYPES = {"application/pdf", "image/jpeg", "image/png"}
    MAX_FILE_SIZE = 2 * 1024 * 1024      # 2 MB per file
    MAX_TOTAL_SIZE = 6 * 1024 * 1024     # 6 MB total

    # Section A: Your Business
    legal_name = forms.CharField(max_length=255)
    registration_doc = forms.CharField(max_length=100)
    document_number = forms.CharField(max_length=100)
    issuing_authority = forms.CharField(max_length=255)
    other_issuing_authority = forms.CharField(max_length=255, required=False)

    # Section B: Tax Registration
    vat_status = forms.CharField(max_length=50)
    vat_trn = forms.CharField(max_length=15, required=False)
    tin = forms.CharField(max_length=10, required=False)

    # Section C: Registered Address
    street_address = forms.CharField(max_length=255)
    area_city = forms.CharField(max_length=255)
    country = forms.CharField(max_length=100)
    emirate = forms.CharField(max_length=100, required=False)
    other_country = forms.CharField(max_length=100, required=False)

    # Section D: E-Invoicing, Payment & Contact
    peppol_id = forms.CharField(max_length=10, required=False)
    peppol_not_received = forms.BooleanField(required=False)
    invoice_email = forms.EmailField()
    contact_name = forms.CharField(max_length=150)
    contact_mobile = forms.CharField(max_length=40)
    bank_name = forms.CharField(max_length=150)
    account_name = forms.CharField(max_length=255)
    iban = forms.CharField(max_length=34)

    # File Uploads
    trn_certificate = forms.FileField(required=False)
    trade_licence = forms.FileField(required=True)
    bank_letter = forms.FileField(required=False)

    # Section E: Confirmation
    signatory_name = forms.CharField(max_length=150)
    signatory_position = forms.CharField(max_length=150)
    signatory_date = forms.DateField()
    signed_confirmation = forms.FileField(required=False)
    declaration_confirm = forms.BooleanField(required=True)

    # Anti-Spam Fields (matches supplier_einvoice.html)
    leave_blank_hp = forms.CharField(required=False, widget=forms.HiddenInput)
    form_rendered_at = forms.FloatField(required=True, widget=forms.HiddenInput)

    def clean_leave_blank_hp(self):
        if self.cleaned_data.get("leave_blank_hp"):
            raise forms.ValidationError("Spam bot detected.")
        return ""

    def clean_form_rendered_at(self):
        rendered_at = self.cleaned_data.get("form_rendered_at")
        if rendered_at is None:
            raise forms.ValidationError("Invalid form submission.")
        elapsed = time.time() - rendered_at
        if elapsed < 3.0:
            raise forms.ValidationError("Form submitted too quickly.")
        if elapsed > 86400:
            raise forms.ValidationError("Form session expired. Please refresh and try again.")
        return rendered_at

    def _validate_single_file(self, uploaded_file, field_label):
        if not uploaded_file:
            return
        if uploaded_file.content_type not in self.ALLOWED_CONTENT_TYPES:
            raise forms.ValidationError(f"{field_label} must be a PDF, JPG, or PNG file.")
        if uploaded_file.size > self.MAX_FILE_SIZE:
            raise forms.ValidationError(f"{field_label} exceeds the 2 MB limit.")

    def clean(self):
        cleaned = super().clean()

        # 1. Conditional Issuing Authority
        if cleaned.get("issuing_authority") == "Other" and not cleaned.get("other_issuing_authority"):
            self.add_error("other_issuing_authority", "Please specify the issuing authority.")

        # 2. Conditional Country / Emirate
        country = cleaned.get("country")
        if country == "United Arab Emirates" and not cleaned.get("emirate"):
            self.add_error("emirate", "Please select an Emirate.")
        elif country == "Other" and not cleaned.get("other_country"):
            self.add_error("other_country", "Please enter the country name.")

        # 3. Conditional Tax Registration & TRN Certificate
        vat_status = cleaned.get("vat_status")
        is_exempt = vat_status in ("Overseas", "Not registered")
        if not is_exempt:
            trn = (cleaned.get("vat_trn") or "").strip()
            tin = (cleaned.get("tin") or "").strip()
            if not re.fullmatch(r"\d{15}", trn):
                self.add_error("vat_trn", "Enter a valid 15-digit numeric VAT TRN.")
            if not re.fullmatch(r"\d{10}", tin):
                self.add_error("tin", "Enter a valid 10-digit numeric TIN.")
            if not cleaned.get("trn_certificate"):
                self.add_error("trn_certificate", "TRN certificate is required for VAT-registered suppliers.")

        # 4. Conditional Peppol ID
        peppol_id = (cleaned.get("peppol_id") or "").strip()
        if vat_status != "Overseas" and not cleaned.get("peppol_not_received"):
            if not re.fullmatch(r"\d{10}", peppol_id):
                self.add_error("peppol_id", "Enter 10 digits or check 'Not received yet'.")

        # 5. Clean & Validate IBAN
        raw_iban = re.sub(r"\s+", "", cleaned.get("iban") or "").upper()
        if country == "United Arab Emirates" and not re.fullmatch(r"AE\d{21}", raw_iban):
            self.add_error("iban", "UAE IBANs must start with AE and contain 23 characters.")
        cleaned["iban"] = raw_iban

        # 6. Validate File Types & Individual/Total Sizes (6 MB cap)
        file_fields = [
            ("trn_certificate", "TRN certificate"),
            ("trade_licence", "Trade licence"),
            ("bank_letter", "Bank letter / cancelled cheque"),
            ("signed_confirmation", "Signature and company stamp"),
        ]
        total_bytes = 0
        for field_name, label in file_fields:
            f = cleaned.get(field_name)
            if f:
                try:
                    self._validate_single_file(f, label)
                    total_bytes += f.size
                except forms.ValidationError as exc:
                    self.add_error(field_name, exc.message)

        if total_bytes > self.MAX_TOTAL_SIZE:
            raise forms.ValidationError("Total size of all uploaded files cannot exceed 6 MB.")

        return cleaned



    
'''import time
from django import forms

class ContactForm(forms.Form):
    name = forms.CharField(max_length=150)
    email = forms.EmailField()
    phone = forms.CharField(max_length=30, required=False)
    subject = forms.CharField(max_length=200)
    message = forms.CharField(widget=forms.Textarea)

    # Honeypot field for bot protection
    website_hp = forms.CharField(required=False, widget=forms.HiddenInput)

    # Timestamp check to block instant bot POST requests
    form_rendered_at = forms.FloatField(required=True, widget=forms.HiddenInput)

    def clean_website_hp(self):
        hp_value = self.cleaned_data.get("website_hp")
        if hp_value:
            raise forms.ValidationError("Spam bot detected.")
        return hp_value

    def clean_form_rendered_at(self):
        rendered_at = self.cleaned_data.get("form_rendered_at")
        if rendered_at is None:
            raise forms.ValidationError("Invalid form submission.")

        elapsed = time.time() - rendered_at
        if elapsed < 3.0:
            raise forms.ValidationError("Form submitted too quickly.")
        if elapsed > 86400:  # Optional: reject stale tokens older than 24 hours
            raise forms.ValidationError("Form session expired. Please refresh and try again.")
        return rendered_at
'''