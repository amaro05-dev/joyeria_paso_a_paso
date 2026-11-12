from decimal import Decimal

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from catalogo.models import Producto

from .forms import CantidadForm


CLAVE_CARRITO = "carrito"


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
