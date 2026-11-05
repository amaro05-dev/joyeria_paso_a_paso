from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

class Categoria(models.Model):
    nombre = models.CharField(max_length=100)
    descripcion = models.TextField(blank=True)
    activa = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre

class Producto(models.Model):
    categoria = models.ForeignKey(Categoria,on_delete=models.PROTECT,related_name="productos")
    nombre = models.CharField(max_length=150)
    descripcion = models.TextField(blank=True)
    imagen = models.ImageField(upload_to="productos/", blank=True)
    precio = models.DecimalField(max_digits=10,decimal_places=2,validators=[MinValueValidator(Decimal("0.00"),message="El precio no puede ser negativo.",),],)
    stock = models.PositiveIntegerField(default=0)
    activo = models.BooleanField(default=True)      

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(precio__gte=0),
                name="producto_precio_no_negativo",
            ),
        ]

    def __str__(self):
        return self.nombre