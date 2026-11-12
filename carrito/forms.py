from django import forms


class CantidadForm(forms.Form):
    cantidad = forms.IntegerField(
        min_value=1,
        label="Cantidad",
    )