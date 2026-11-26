from django import forms

from .models import Pedido


class PedidoCheckoutForm(forms.ModelForm):
    class Meta:
        model = Pedido

        fields = [
            "nombre_comprador",
            "email",
            "telefono",
            "empresa_envio",
            "region",
            "comuna",
            "sucursal_envio",
            "observaciones",
        ]

        labels = {
            "nombre_comprador": "Nombre completo",
            "email": "Correo electrónico",
            "telefono": "Teléfono",
            "empresa_envio": "Empresa de envío",
            "region": "Región",
            "comuna": "Comuna",
            "sucursal_envio": "Sucursal de destino",
            "observaciones": "Observaciones",
        }

        widgets = {
            "observaciones": forms.Textarea(
                attrs={"rows": 3},
            ),
        }