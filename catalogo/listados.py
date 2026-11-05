from django.core.paginator import Paginator
from django.db.models import Q


def preparar_listado(productos, parametros):
    busqueda = parametros.get("q", "").strip()
    orden = parametros.get("orden", "nombre")
    solo_disponibles = parametros.get("disponibles") == "1"

    opciones_orden = {
        "nombre": ("nombre", "pk"),
        "precio_asc": ("precio", "nombre", "pk"),
        "precio_desc": ("-precio", "nombre", "pk"),
    }

    if orden not in opciones_orden:
        orden = "nombre"

    if busqueda:
        productos = productos.filter(
            Q(nombre__icontains=busqueda)
            | Q(descripcion__icontains=busqueda)
        )

    if solo_disponibles:
        productos = productos.filter(stock__gt=0)

    productos = productos.order_by(*opciones_orden[orden])

    paginador = Paginator(productos, 6)
    pagina = paginador.get_page(parametros.get("page"))

    return {
        "productos": pagina,
        "pagina": pagina,
        "busqueda": busqueda,
        "orden": orden,
        "solo_disponibles": solo_disponibles,
    }