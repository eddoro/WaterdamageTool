"""Forms for managing employee records and user profile display in accounts."""

from django import forms

from accounts.models import Mitarbeiter


class MitarbeiterForm(forms.ModelForm):
    """Form for creating or updating an employee record within a Standort."""

    class Meta:
        model = Mitarbeiter
        fields = [
            "vorname",
            "nachname",
            "personalnummer",
            "standort",
            "abteilung",
            "telefon",
            "aktiv",
        ]
        widgets = {
            "vorname": forms.TextInput(attrs={"class": "form-control"}),
            "nachname": forms.TextInput(attrs={"class": "form-control"}),
            "personalnummer": forms.TextInput(attrs={"class": "form-control"}),
            "standort": forms.Select(attrs={"class": "form-select"}),
            "abteilung": forms.Select(attrs={"class": "form-select"}),
            "telefon": forms.TextInput(attrs={"class": "form-control"}),
            "aktiv": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
