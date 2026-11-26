from django.contrib import admin

from .models import Categoria, DetallePedido, Pedido, Producto


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("id", "nombre", "activa")
    search_fields = ("nombre",)
    list_filter = ("activa",)


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "nombre",
        "categoria",
        "precio",
        "stock",
        "activo",
    )
    search_fields = ("nombre",)
    list_filter = ("categoria", "activo")


class DetallePedidoInline(admin.TabularInline):
    model = DetallePedido

    extra = 0
    can_delete = False

    fields = (
        "producto",
        "nombre_producto",
        "precio_unitario",
        "cantidad",
        "subtotal",
    )

    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "nombre_comprador",
        "email",
        "usuario",
        "estado",
        "empresa_envio",
        "creado",
    )

    list_filter = (
        "estado",
        "empresa_envio",
        "creado",
    )

    search_fields = (
        "=id",
        "nombre_comprador",
        "email",
        "telefono",
        "sucursal_envio",
    )

    list_select_related = ("usuario",)

    ordering = ("-creado", "-pk")

    readonly_fields = (
        "id",
        "usuario",
        "nombre_comprador",
        "email",
        "telefono",
        "empresa_envio",
        "region",
        "comuna",
        "sucursal_envio",
        "observaciones",
        "estado",
        "creado",
        "actualizado",
        "total",
    )

    fieldsets = (
        (
            "Información del pedido",
            {
                "fields": (
                    "id",
                    "usuario",
                    "estado",
                    "creado",
                    "actualizado",
                ),
            },
        ),
        (
            "Datos del comprador",
            {
                "fields": (
                    "nombre_comprador",
                    "email",
                    "telefono",
                ),
            },
        ),
        (
            "Despacho a sucursal",
            {
                "fields": (
                    "empresa_envio",
                    "region",
                    "comuna",
                    "sucursal_envio",
                ),
            },
        ),
        (
            "Información adicional",
            {
                "fields": (
                    "observaciones",
                    "total",
                ),
            },
        ),
    )

    inlines = [DetallePedidoInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False