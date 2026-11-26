from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from .models import Categoria, DetallePedido, Pago, Pedido, Producto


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


    actions = ["marcar_en_preparacion", "marcar_enviado","marcar_cancelado",]

    def has_gestionar_permission(self, request):
        return request.user.has_perm("catalogo.change_pedido")

    def _cambiar_estado_masivo(self, request, queryset, nuevo_estado):
        cambiados = 0
        omitidos = 0

        for pedido in queryset:
            try:
                pedido.cambiar_estado(nuevo_estado)
                cambiados += 1
            except ValidationError:
                omitidos += 1

        etiqueta = Pedido.Estado(nuevo_estado).label

        if cambiados:
            self.message_user(
                request,
                f"{cambiados} pedido(s) actualizado(s) a «{etiqueta}».",
                messages.SUCCESS,
            )

        if omitidos:
            self.message_user(
                request,
                f"{omitidos} pedido(s) omitido(s): su estado actual "
                f"no permite pasar a «{etiqueta}».",
                messages.WARNING,
            )

    @admin.action(
        description="Marcar como en preparación",
        permissions=["gestionar"],
    )
    def marcar_en_preparacion(self, request, queryset):
        self._cambiar_estado_masivo(
            request,
            queryset,
            Pedido.Estado.EN_PREPARACION,
        )

    @admin.action(
        description="Marcar como enviado",
        permissions=["gestionar"],
    )
    def marcar_enviado(self, request, queryset):
        self._cambiar_estado_masivo(
            request,
            queryset,
            Pedido.Estado.ENVIADO,
        )


    @admin.action(
        description="Cancelar pedido y devolver stock",
        permissions=["gestionar"],
    )
    def marcar_cancelado(self, request, queryset):
        self._cambiar_estado_masivo(
            request,
            queryset,
            Pedido.Estado.CANCELADO,
        )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(Pago)
class PagoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "pedido",
        "buy_order",
        "monto",
        "estado",
        "codigo_respuesta",
        "creado",
    )
    list_filter = ("estado", "creado")
    search_fields = ("=pedido__id", "buy_order", "token")
    list_select_related = ("pedido",)
    readonly_fields = [campo.name for campo in Pago._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False