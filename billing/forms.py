"""Forms for quotes, line items, work records, and invoice booking."""

from django import forms

from billing.models import Arbeitsnachweis, Buchungskonto, Rechnung


class PositionForm(forms.Form):
    """Form for adding a line item to an Angebot or draft Rechnung."""

    beschreibung = forms.CharField(
        max_length=255,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "Leistungsbeschreibung"}
        ),
    )
    menge = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        initial="1.00",
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )
    einheit = forms.CharField(
        max_length=20,
        initial="Stk",
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    einzelpreis = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )


class ArbeitsnachweisForm(forms.ModelForm):
    """Form for recording field employee labor hours on an Auftrag."""

    class Meta:
        model = Arbeitsnachweis
        fields = ["mitarbeiter", "datum", "stunden", "beschreibung"]
        widgets = {
            "mitarbeiter": forms.Select(attrs={"class": "form-select"}),
            "datum": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "stunden": forms.NumberInput(attrs={"class": "form-control", "step": "0.25"}),
            "beschreibung": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }


class RechnungKontoForm(forms.ModelForm):
    """Form for assigning a booking account (Buchungskonto) to a draft invoice."""

    class Meta:
        model = Rechnung
        fields = ["buchungskonto"]
        widgets = {
            "buchungskonto": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args: object, **kwargs: object) -> None:
        """Filter booking account choices to active accounts."""
        super().__init__(*args, **kwargs)
        self.fields["buchungskonto"].queryset = Buchungskonto.objects.filter(aktiv=True)
