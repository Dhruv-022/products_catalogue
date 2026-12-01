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
        if elapsed > 86400:  # Optional: reject stale tokens older than 24 hours
            raise forms.ValidationError("Form session expired. Please refresh and try again.")
        return rendered_at