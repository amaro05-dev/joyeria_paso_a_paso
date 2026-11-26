from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from catalogo.models import Pedido

from .forms import RegistroClienteForm


@require_http_methods(["GET", "POST"])
def registro(request):
    if request.user.is_authenticated:
        return redirect("catalogo:catalogo")

    if request.method == "POST":
        formulario = RegistroClienteForm(request.POST)

        if formulario.is_valid():
            usuario = formulario.save()
            login(request, usuario)

            return redirect("catalogo:catalogo")
    else:
        formulario = RegistroClienteForm()

    return render(
        request,
        "cuentas/registro.html",
        {"form": formulario},
    )


@login_required
@require_GET
def mis_pedidos(request):
    pedidos = (
        Pedido.objects
        .filter(usuario=request.user)
        .prefetch_related("detalles")
        .order_by("-creado", "-pk")
    )

    pagina = Paginator(pedidos, 10).get_page(request.GET.get("page"))

    return render(
        request,
        "cuentas/mis_pedidos.html",
        {"pagina": pagina},
    )


@login_required
@require_GET
def detalle_pedido(request, pk):
    pedido = get_object_or_404(
        Pedido.objects.prefetch_related("detalles"),
        pk=pk,
        usuario=request.user,
    )

    return render(
        request,
        "cuentas/detalle_pedido.html",
        {
            "pedido": pedido,
            "detalles": pedido.detalles.all(),
            "total": pedido.total,
        },
    )