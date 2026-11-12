from django import forms
from django.contrib.auth.forms import UserCreationForm


class RegistroClienteForm(UserCreationForm):
    email = forms.EmailField(
        label="Correo electrónico",
        required=True,
    )

    class Meta(UserCreationForm.Meta):
        fields = (
            "username",
            "first_name",
            "last_name",
            "email",
        )
        labels = {
            "username": "Nombre de usuario",
            "first_name": "Nombre",
            "last_name": "Apellido",
        }