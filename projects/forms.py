"""Forms for projects, jobs, appointments, reports, and documents."""

from django import forms

from projects.models import Auftrag, Bericht, Dokument, Kunde, Projekt, Termin


class KundeForm(forms.ModelForm):
    """Form for creating or editing customer records including payment terms."""

    class Meta:
        model = Kunde
        fields = [
            "kundennummer",
            "name",
            "standort",
            "adresse",
            "email",
            "telefon",
            "zahlungsziel_tage",
            "skonto_prozent",
            "skonto_tage",
        ]
        widgets = {
            "kundennummer": forms.TextInput(attrs={"class": "form-control"}),
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "standort": forms.Select(attrs={"class": "form-select"}),
            "adresse": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "telefon": forms.TextInput(attrs={"class": "form-control"}),
            "zahlungsziel_tage": forms.NumberInput(attrs={"class": "form-control"}),
            "skonto_prozent": forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
            "skonto_tage": forms.NumberInput(attrs={"class": "form-control"}),
        }


class ProjektForm(forms.ModelForm):
    """Form for opening a new damage project."""

    class Meta:
        model = Projekt
        fields = [
            "titel",
            "kunde",
            "schadenadresse",
            "gebaeude_info",
            "mieter_info",
            "versicherung_info",
            "schadennummer",
        ]
        widgets = {
            "titel": forms.TextInput(attrs={"class": "form-control"}),
            "kunde": forms.Select(attrs={"class": "form-select select2"}),
            "schadenadresse": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "gebaeude_info": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "mieter_info": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "versicherung_info": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "schadennummer": forms.TextInput(attrs={"class": "form-control"}),
        }


class AuftragForm(forms.ModelForm):
    """Form for adding a department job inside a project."""

    class Meta:
        model = Auftrag
        fields = ["abteilung", "titel", "beschreibung", "bauleiter"]
        widgets = {
            "abteilung": forms.Select(attrs={"class": "form-select"}),
            "titel": forms.TextInput(attrs={"class": "form-control"}),
            "beschreibung": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "bauleiter": forms.Select(attrs={"class": "form-select"}),
        }


class TerminForm(forms.ModelForm):
    """Form for scheduling an appointment on an Auftrag."""

    class Meta:
        model = Termin
        fields = ["titel", "start_zeit", "end_zeit", "mitarbeiter", "notizen"]
        widgets = {
            "titel": forms.TextInput(attrs={"class": "form-control"}),
            "start_zeit": forms.DateTimeInput(
                attrs={"class": "form-control", "type": "datetime-local"}
            ),
            "end_zeit": forms.DateTimeInput(
                attrs={"class": "form-control", "type": "datetime-local"}
            ),
            "mitarbeiter": forms.Select(attrs={"class": "form-select"}),
            "notizen": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }


class BerichtForm(forms.ModelForm):
    """Form for recording a site report or drying log entry."""

    class Meta:
        model = Bericht
        fields = ["titel", "inhalt", "feuchtigkeitsmessung"]
        widgets = {
            "titel": forms.TextInput(attrs={"class": "form-control"}),
            "inhalt": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "feuchtigkeitsmessung": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }


class DokumentForm(forms.ModelForm):
    """Form for uploading photos or documents to an Auftrag."""

    class Meta:
        model = Dokument
        fields = ["titel", "typ", "datei", "extern_sichtbar"]
        widgets = {
            "titel": forms.TextInput(attrs={"class": "form-control"}),
            "typ": forms.Select(attrs={"class": "form-select"}),
            "datei": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "extern_sichtbar": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
