from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import F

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


class Pedido(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        PAGADO = "pagado", "Pagado"
        EN_PREPARACION = "en_preparacion", "En preparación"
        ENVIADO = "enviado", "Enviado"
        CANCELADO = "cancelado", "Cancelado"

    class EmpresaEnvio(models.TextChoices):
        STARKEN = "starken", "Starken"
        BLUE_EXPRESS = "blue_express", "Blue Express"

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pedidos",
    )

    clave_checkout = models.UUIDField(
        null=True,
        blank=True,
        unique=True,
        editable=False,
    )

    nombre_comprador = models.CharField(max_length=150)
    email = models.EmailField()
    telefono = models.CharField(max_length=30)

    empresa_envio = models.CharField(
        max_length=20,
        choices=EmpresaEnvio.choices,
    )
    region = models.CharField(max_length=100)
    comuna = models.CharField(max_length=100)
    sucursal_envio = models.CharField(max_length=200)

    observaciones = models.TextField(blank=True)

    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
    )

    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    TRANSICIONES = {
        Estado.PENDIENTE: {Estado.PAGADO, Estado.CANCELADO},
        Estado.PAGADO: {Estado.EN_PREPARACION},
        Estado.EN_PREPARACION: {Estado.ENVIADO},
        Estado.ENVIADO: set(),
        Estado.CANCELADO: set(),
    }

    class Meta:
        ordering = ["-creado", "-pk"]
        verbose_name = "pedido"
        verbose_name_plural = "pedidos"

    @property
    def total(self):
        return sum(
            (detalle.subtotal for detalle in self.detalles.all()),
            Decimal("0.00"),
        )

    def puede_pasar_a(self, nuevo_estado):
        return nuevo_estado in self.TRANSICIONES.get(self.estado, set())

    def cambiar_estado(self, nuevo_estado):
        with transaction.atomic():
            actual = Pedido.objects.select_for_update().get(pk=self.pk)

            if not actual.puede_pasar_a(nuevo_estado):
                raise ValidationError(
                    f"No se puede pasar de «{actual.get_estado_display()}» "
                    f"a «{nuevo_estado}»."
                )

            if nuevo_estado == self.Estado.CANCELADO:
                for detalle in actual.detalles.order_by("producto_id"):
                    Producto.objects.filter(pk=detalle.producto_id).update(
                        stock=F("stock") + detalle.cantidad
                    )

            actual.estado = nuevo_estado
            actual.save(update_fields=["estado", "actualizado"])

        self.estado = actual.estado
        self.actualizado = actual.actualizado

    def cancelar(self):
        self.cambiar_estado(self.Estado.CANCELADO)


    def __str__(self):
        return f"Pedido #{self.pk} - {self.nombre_comprador}"


class DetallePedido(models.Model):
    pedido = models.ForeignKey(
        Pedido,
        on_delete=models.CASCADE,
        related_name="detalles",
    )
    producto = models.ForeignKey(
        Producto,
        on_delete=models.PROTECT,
        related_name="detalles_pedido",
    )

    nombre_producto = models.CharField(max_length=150)

    precio_unitario = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[
            MinValueValidator(
                Decimal("0.00"),
                message="El precio unitario no puede ser negativo.",
            ),
        ],
    )

    cantidad = models.PositiveIntegerField(
        validators=[
            MinValueValidator(
                1,
                message="La cantidad debe ser al menos 1.",
            ),
        ],
    )

    class Meta:
        ordering = ["pk"]
        verbose_name = "detalle de pedido"
        verbose_name_plural = "detalles de pedido"

        constraints = [
            models.CheckConstraint(
                condition=models.Q(precio_unitario__gte=0),
                name="detalle_precio_no_negativo",
            ),
            models.CheckConstraint(
                condition=models.Q(cantidad__gte=1),
                name="detalle_cantidad_positiva",
            ),
            models.UniqueConstraint(
                fields=["pedido", "producto"],
                name="detalle_producto_unico_por_pedido",
            ),
        ]

    @property
    def subtotal(self):
        return self.precio_unitario * self.cantidad

    def __str__(self):
        return (
            f"{self.nombre_producto} x {self.cantidad} "
            f"- Pedido #{self.pedido_id}"
        )

class Pago(models.Model):
    class Estado(models.TextChoices):
        INICIADO = "iniciado", "Iniciado"
        APROBADO = "aprobado", "Aprobado"
        RECHAZADO = "rechazado", "Rechazado"
        ABORTADO = "abortado", "Abortado"
        EXPIRADO = "expirado", "Expirado"

    pedido = models.ForeignKey(
        Pedido,
        on_delete=models.PROTECT,
        related_name="pagos",
    )

    buy_order = models.CharField(max_length=64, unique=True)
    session_id = models.CharField(max_length=64)
    token = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True,
    )

    monto = models.PositiveIntegerField()

    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.INICIADO,
    )

    codigo_respuesta = models.SmallIntegerField(null=True, blank=True)
    codigo_autorizacion = models.CharField(max_length=20, blank=True)
    ultimos_digitos = models.CharField(max_length=4, blank=True)
    respuesta = models.JSONField(null=True, blank=True)

    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-creado", "-pk"]
        verbose_name = "pago"
        verbose_name_plural = "pagos"

        constraints = [
            models.CheckConstraint(
                condition=models.Q(monto__gte=1),
                name="pago_monto_positivo",
            ),
            models.UniqueConstraint(
                fields=["pedido"],
                condition=models.Q(estado="iniciado"),
                name="un_pago_iniciado_por_pedido",
            ),
            models.UniqueConstraint(
                fields=["pedido"],
                condition=models.Q(estado="aprobado"),
                name="un_pago_aprobado_por_pedido",
            ),
        ]

    def __str__(self):
        return f"Pago {self.buy_order} - Pedido #{self.pedido_id}"