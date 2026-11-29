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

from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt

from catalogo.forms import PedidoCheckoutForm
from catalogo.models import Pago, Pedido, Producto
from catalogo.pagos import ErrorPago, iniciar_pago, procesar_retorno
from catalogo.services import ErrorCheckout, confirmar_checkout

from .forms import CantidadForm


CLAVE_CARRITO = "carrito"
CLAVE_CHECKOUT = "checkout_clave"
CLAVE_PEDIDOS_PROPIOS = "pedidos_propios"
CLAVE_PAGOS_RESTAURADOS = "pagos_restaurados"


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

            messages.success(
                request,
                "Reservamos tu pedido. Falta completar el pago.",
            )

            return redirect("carrito:pago_pendiente", pk=pedido.pk)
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



def obtener_pedido_propio(request, pk):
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

    return pedido


def restaurar_carrito(request, pedido):
    if obtener_carrito(request):
        return False

    restaurados = request.session.get(CLAVE_PAGOS_RESTAURADOS, [])

    if pedido.pk in restaurados:
        return False

    request.session[CLAVE_PAGOS_RESTAURADOS] = (restaurados + [pedido.pk])[-20:]

    carrito = {}
    detalles = pedido.detalles.select_related("producto__categoria")

    for detalle in detalles:
        producto = detalle.producto

        if (
            producto.activo
            and producto.categoria.activa
            and producto.stock > 0
        ):
            carrito[str(producto.pk)] = min(
                detalle.cantidad,
                producto.stock,
            )

    if not carrito:
        return False

    guardar_carrito(request, carrito)
    return True


@require_GET
def pedido_recibido(request, pk):
    pedido = obtener_pedido_propio(request, pk)

    if pedido.estado == Pedido.Estado.PENDIENTE:
        return redirect("carrito:pago_pendiente", pk=pedido.pk)

    return render(
        request,
        "carrito/pedido_recibido.html",
        {
            "pedido": pedido,
            "detalles": pedido.detalles.all(),
            "total": pedido.total,
        },
    )


@require_GET
def pago_pendiente(request, pk):
    pedido = obtener_pedido_propio(request, pk)

    if pedido.estado != Pedido.Estado.PENDIENTE:
        return redirect("carrito:pedido_recibido", pk=pedido.pk)

    return render(
        request,
        "carrito/pago_pendiente.html",
        {
            "pedido": pedido,
            "detalles": pedido.detalles.all(),
            "total": pedido.total,
        },
    )


@require_POST
def iniciar_pago_webpay(request, pk):
    pedido = obtener_pedido_propio(request, pk)

    if pedido.estado != Pedido.Estado.PENDIENTE:
        return redirect("carrito:pedido_recibido", pk=pedido.pk)

    return_url = request.build_absolute_uri(
        reverse("carrito:retorno_webpay")
    )

    try:
        pago, url = iniciar_pago(pedido, return_url)
    except ErrorPago as error:
        messages.error(request, str(error))
        return redirect("carrito:pago_pendiente", pk=pedido.pk)

    return render(
        request,
        "carrito/redirigir_webpay.html",
        {"url": url, "token": pago.token},
    )


@csrf_exempt
@require_http_methods(["GET", "POST"])
def retorno_webpay(request):
    parametros = request.POST if request.method == "POST" else request.GET

    try:
        pago = procesar_retorno(parametros)
    except ErrorPago:
        return redirect("carrito:pago_error")

    return redirect("carrito:resultado_pago", buy_order=pago.buy_order)


@require_GET
def resultado_pago(request, buy_order):
    pago = get_object_or_404(
        Pago.objects.select_related("pedido"),
        buy_order=buy_order,
    )
    pedido = obtener_pedido_propio(request, pago.pedido_id)

    if pago.estado == Pago.Estado.APROBADO:
        if pedido.estado in (
            Pedido.Estado.PAGADO,
            Pedido.Estado.EN_PREPARACION,
            Pedido.Estado.ENVIADO,
        ):
            messages.success(request, "Recibimos tu pago.")
            return redirect("carrito:pedido_recibido", pk=pedido.pk)

        return render(
            request,
            "carrito/resultado_pago.html",
            {"pago": pago, "pedido": pedido, "revision_manual": True},
        )

    carrito_restaurado = False

    if pago.estado in (
        Pago.Estado.RECHAZADO,
        Pago.Estado.ABORTADO,
        Pago.Estado.EXPIRADO,
    ):
        carrito_restaurado = restaurar_carrito(request, pedido)

    return render(
        request,
        "carrito/resultado_pago.html",
        {
            "pago": pago,
            "pedido": pedido,
            "revision_manual": False,
            "carrito_restaurado": carrito_restaurado,
        },
    )


@require_GET
def pago_error(request):
    return render(request, "carrito/pago_error.html")


@require_POST
def cancelar_pendiente(request, pk):
    pedido = obtener_pedido_propio(request, pk)

    if pedido.pagos.filter(estado=Pago.Estado.INICIADO).exists():
        messages.error(
            request,
            "Tienes un pago en curso. Espera a que termine o expire "
            "antes de cancelar el pedido.",
        )
        return redirect("carrito:pago_pendiente", pk=pedido.pk)

    if pedido.estado != Pedido.Estado.PENDIENTE:
        return redirect("carrito:pedido_recibido", pk=pedido.pk)

    pedido.cancelar()
    restaurar_carrito(request, pedido)

    messages.success(
        request,
        "Cancelamos tu pedido y dejamos tus productos en el carrito.",
    )

    return redirect("carrito:detalle")