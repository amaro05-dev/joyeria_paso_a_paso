from decimal import Decimal
from uuid import uuid4

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import (
    require_GET,
    require_http_methods,
    require_POST,
)

from catalogo.forms import PedidoCheckoutForm
from catalogo.models import Pedido, Producto
from catalogo.services import ErrorCheckout, confirmar_checkout

from .forms import CantidadForm


CLAVE_CARRITO = "carrito"
CLAVE_CHECKOUT = "checkout_clave"
CLAVE_PEDIDOS_PROPIOS = "pedidos_propios"


def obtener_carrito(request):
    return request.session.get(CLAVE_CARRITO, {}).copy()


def guardar_carrito(request, carrito):
    request.session[CLAVE_CARRITO] = carrito


def obtener_producto_publico(pk):
    return get_object_or_404(
        Producto,
        pk=pk,
        activo=True,
        categoria__activa=True,
    )


@require_GET
def detalle(request):
    carrito = obtener_carrito(request)

    productos = Producto.objects.filter(
        pk__in=carrito.keys(),
        activo=True,
        categoria__activa=True,
    ).select_related("categoria").order_by("nombre", "pk")

    carrito_actualizado = {}
    items = []
    total = Decimal("0.00")
    total_unidades = 0

    for producto in productos:
        cantidad_anterior = carrito[str(producto.pk)]
        cantidad = min(cantidad_anterior, producto.stock)

        if cantidad < 1:
            continue

        subtotal = producto.precio * cantidad

        carrito_actualizado[str(producto.pk)] = cantidad

        items.append({
            "producto": producto,
            "cantidad": cantidad,
            "subtotal": subtotal,
        })

        total += subtotal
        total_unidades += cantidad

    if carrito_actualizado != carrito:
        guardar_carrito(request, carrito_actualizado)

        messages.warning(
            request,
            "Actualizamos tu carrito por cambios de stock "
            "o disponibilidad de los productos.",
        )

    return render(
        request,
        "carrito/detalle.html",
        {
            "items": items,
            "total": total,
            "total_unidades": total_unidades,
        },
    )


@require_POST
def agregar(request, pk):
    producto = obtener_producto_publico(pk)
    formulario = CantidadForm(request.POST)

    if not formulario.is_valid():
        messages.error(
            request,
            "Ingresa una cantidad entera mayor que cero.",
        )
        return redirect("carrito:detalle")

    carrito = obtener_carrito(request)
    clave = str(producto.pk)

    cantidad_actual = carrito.get(clave, 0)
    cantidad_agregada = formulario.cleaned_data["cantidad"]
    cantidad_total = cantidad_actual + cantidad_agregada

    if cantidad_total > producto.stock:
        messages.error(
            request,
            f"No puedes superar el stock disponible de "
            f"{producto.nombre}: {producto.stock} unidades.",
        )
        return redirect("carrito:detalle")

    carrito[clave] = cantidad_total
    guardar_carrito(request, carrito)

    messages.success(
        request,
        f"Agregaste {cantidad_agregada} unidad(es) de "
        f"{producto.nombre} al carrito.",
    )

    return redirect("carrito:detalle")


@require_POST
def actualizar(request, pk):
    carrito = obtener_carrito(request)
    clave = str(pk)

    if clave not in carrito:
        messages.error(
            request,
            "Ese producto no está en tu carrito.",
        )
        return redirect("carrito:detalle")

    producto = obtener_producto_publico(pk)
    formulario = CantidadForm(request.POST)

    if not formulario.is_valid():
        messages.error(
            request,
            "Ingresa una cantidad entera mayor que cero.",
        )
        return redirect("carrito:detalle")

    cantidad = formulario.cleaned_data["cantidad"]

    if cantidad > producto.stock:
        messages.error(
            request,
            f"Solo quedan {producto.stock} unidades de "
            f"{producto.nombre}.",
        )
        return redirect("carrito:detalle")

    carrito[clave] = cantidad
    guardar_carrito(request, carrito)

    messages.success(
        request,
        "Cantidad actualizada.",
    )

    return redirect("carrito:detalle")


@require_POST
def eliminar(request, pk):
    carrito = obtener_carrito(request)
    clave = str(pk)

    if clave in carrito:
        del carrito[clave]
        guardar_carrito(request, carrito)

        messages.success(
            request,
            "Producto eliminado del carrito.",
        )

    return redirect("carrito:detalle")


@require_POST
def vaciar(request):
    guardar_carrito(request, {})

    messages.success(
        request,
        "Vaciaste tu carrito.",
    )

    return redirect("carrito:detalle")
# Create your views here.


def construir_resumen(carrito):
    productos = Producto.objects.filter(
        pk__in=carrito.keys(),
        activo=True,
        categoria__activa=True,
    ).select_related("categoria").order_by("nombre", "pk")

    carrito_ajustado = {}
    items = []
    total = Decimal("0.00")
    total_unidades = 0

    for producto in productos:
        cantidad = min(carrito[str(producto.pk)], producto.stock)

        if cantidad < 1:
            continue

        subtotal = producto.precio * cantidad
        carrito_ajustado[str(producto.pk)] = cantidad

        items.append({
            "producto": producto,
            "cantidad": cantidad,
            "subtotal": subtotal,
        })

        total += subtotal
        total_unidades += cantidad

    return items, total, total_unidades, carrito_ajustado


@require_http_methods(["GET", "POST"])
def checkout(request):
    carrito = obtener_carrito(request)

    items, total, total_unidades, carrito_ajustado = construir_resumen(
        carrito
    )

    if carrito_ajustado != carrito:
        guardar_carrito(request, carrito_ajustado)

        messages.warning(
            request,
            "Actualizamos tu carrito por cambios de stock "
            "o disponibilidad. Revísalo antes de continuar.",
        )

        return redirect("carrito:detalle")

    if not items:
        messages.error(request, "Tu carrito está vacío.")
        return redirect("carrito:detalle")

    if CLAVE_CHECKOUT not in request.session:
        request.session[CLAVE_CHECKOUT] = str(uuid4())

    if request.method == "POST":
        formulario = PedidoCheckoutForm(request.POST)

        if formulario.is_valid():
            usuario = request.user if request.user.is_authenticated else None

            try:
                pedido = confirmar_checkout(
                    clave_checkout=request.session[CLAVE_CHECKOUT],
                    carrito=carrito_ajustado,
                    datos=request.POST,
                    usuario=usuario,
                )
            except ErrorCheckout as error:
                messages.error(request, str(error))
                return redirect("carrito:detalle")

            propios = request.session.get(CLAVE_PEDIDOS_PROPIOS, [])

            if pedido.pk not in propios:
                propios.append(pedido.pk)

            request.session[CLAVE_PEDIDOS_PROPIOS] = propios[-20:]
            request.session.pop(CLAVE_CHECKOUT, None)
            guardar_carrito(request, {})

            messages.success(request, "Recibimos tu pedido.")

            return redirect("carrito:pedido_recibido", pk=pedido.pk)
    else:
        initial = {}

        if request.user.is_authenticated:
            initial = {
                "nombre_comprador": request.user.get_full_name(),
                "email": request.user.email,
            }

        formulario = PedidoCheckoutForm(initial=initial)

    return render(
        request,
        "carrito/checkout.html",
        {
            "items": items,
            "total": total,
            "total_unidades": total_unidades,
            "formulario": formulario,
        },
    )


@require_GET
def pedido_recibido(request, pk):
    pedido = get_object_or_404(
        Pedido.objects.prefetch_related("detalles"),
        pk=pk,
    )

    es_propio_en_sesion = pk in request.session.get(
        CLAVE_PEDIDOS_PROPIOS,
        [],
    )
    es_del_usuario = (
        request.user.is_authenticated
        and pedido.usuario_id == request.user.pk
    )

    if not (es_propio_en_sesion or es_del_usuario):
        raise Http404("Pedido no encontrado.")

    return render(
        request,
        "carrito/pedido_recibido.html",
        {
            "pedido": pedido,
            "detalles": pedido.detalles.all(),
            "total": pedido.total,
        },
    )