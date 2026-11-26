from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import F

from django.db import transaction
from django.db.models import F

from .forms import PedidoCheckoutForm
from .models import DetallePedido, Producto, Pedido


class ErrorCheckout(Exception):
    """Error de negocio que impide crear el pedido."""


def validar_carrito(carrito):
    if not isinstance(carrito, dict) or not carrito:
        raise ErrorCheckout("Tu carrito está vacío.")

    cantidades = {}

    for clave, cantidad in carrito.items():
        try:
            producto_id = int(clave)
        except (TypeError, ValueError, OverflowError):
            raise ErrorCheckout(
                "El carrito contiene un producto inválido."
            ) from None

        if producto_id < 1 or producto_id > 9223372036854775807:
            raise ErrorCheckout(
                "El carrito contiene un producto inválido."
            )

        if type(cantidad) is not int or cantidad < 1:
            raise ErrorCheckout(
                "El carrito contiene una cantidad inválida."
            )

        if producto_id in cantidades:
            raise ErrorCheckout(
                "El carrito contiene un producto duplicado."
            )

        cantidades[producto_id] = cantidad

    return cantidades

@transaction.atomic
def crear_pedido_desde_carrito(
    *,
    carrito,
    datos,
    usuario=None,
    clave_checkout=None,
):
    cantidades = validar_carrito(carrito)
    
    formulario = PedidoCheckoutForm(datos)

    if not formulario.is_valid():
        raise ErrorCheckout(
            "Revisa los datos del comprador y del despacho."
        )

    productos = list(
        Producto.objects
        .select_related("categoria")
        .select_for_update()
        .filter(pk__in=cantidades)
        .order_by("pk")
    )

    if len(productos) != len(cantidades):
        raise ErrorCheckout(
            "Uno de los productos del carrito ya no existe."
        )

    for producto in productos:
        if not producto.activo or not producto.categoria.activa:
            raise ErrorCheckout(
                f"{producto.nombre} ya no está disponible."
            )

        cantidad = cantidades[producto.pk]

        if cantidad > producto.stock:
            raise ErrorCheckout(
                f"Stock insuficiente para {producto.nombre}. "
                f"Disponible: {producto.stock}."
            )

    pedido = formulario.save(commit=False)

    pedido.clave_checkout = clave_checkout

    if usuario is not None and usuario.is_authenticated:
        pedido.usuario = usuario
    else:
        pedido.usuario = None

    pedido.save()

    for producto in productos:
        cantidad = cantidades[producto.pk]

        detalle = DetallePedido(
            pedido=pedido,
            producto=producto,
            nombre_producto=producto.nombre,
            precio_unitario=producto.precio,
            cantidad=cantidad,
        )

        detalle.full_clean()
        detalle.save()

        filas_actualizadas = Producto.objects.filter(
            pk=producto.pk,
            stock__gte=cantidad,
        ).update(
            stock=F("stock") - cantidad,
        )

        if filas_actualizadas != 1:
            raise ErrorCheckout(
                f"No se pudo actualizar el stock de "
                f"{producto.nombre}."
            )

    return pedido

def confirmar_checkout(
    *,
    clave_checkout,
    carrito,
    datos,
    usuario=None,
):
    try:
        clave = UUID(str(clave_checkout))
    except (ValueError, TypeError, AttributeError):
        raise ErrorCheckout(
            "La clave del checkout no es válida."
        ) from None

    pedido_existente = Pedido.objects.filter(
        clave_checkout=clave,
    ).first()

    if pedido_existente is not None:
        return pedido_existente

    try:
        return crear_pedido_desde_carrito(
            carrito=carrito,
            datos=datos,
            usuario=usuario,
            clave_checkout=clave,
        )
    except (IntegrityError, ErrorCheckout):
        pedido_existente = Pedido.objects.filter(
            clave_checkout=clave,
        ).first()

        if pedido_existente is not None:
            return pedido_existente

        raise