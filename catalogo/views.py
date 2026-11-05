from django.shortcuts import get_object_or_404, render

from .listados import preparar_listado
from .models import Categoria, Producto


def catalogo(request):
    categorias = (
        Categoria.objects
        .filter(activa=True)
        .order_by("nombre")
    )

    productos = (
        Producto.objects
        .filter(activo=True, categoria__activa=True)
        .select_related("categoria")
    )

    context = preparar_listado(productos, request.GET)
    context["categorias"] = categorias

    return render(
        request,
        "catalogo/catalogo.html",
        context,
    )


def detalle_producto(request, pk):
    producto = get_object_or_404(
        Producto.objects.select_related("categoria"),
        pk=pk,
        activo=True,
        categoria__activa=True,
    )

    context = {
        "producto": producto,
    }

    return render(
        request,
        "catalogo/detalle_producto.html",
        context,
    )


def productos_por_categoria(request, pk):
    categoria = get_object_or_404(
        Categoria,
        pk=pk,
        activa=True,
    )

    productos = (
        Producto.objects
        .filter(categoria=categoria, activo=True)
        .select_related("categoria")
    )

    context = preparar_listado(productos, request.GET)
    context["categoria"] = categoria

    return render(
        request,
        "catalogo/productos_por_categoria.html",
        context,
    )