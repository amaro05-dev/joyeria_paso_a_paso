from django.urls import path

from . import views


app_name = "carrito"

urlpatterns = [
    path("", views.detalle, name="detalle"),
    path("agregar/<int:pk>/", views.agregar, name="agregar"),
    path("actualizar/<int:pk>/", views.actualizar, name="actualizar"),
    path("eliminar/<int:pk>/", views.eliminar, name="eliminar"),
    path("vaciar/", views.vaciar, name="vaciar"),
    path("checkout/", views.checkout, name="checkout"),
    path(
        "pedido/<int:pk>/recibido/",
        views.pedido_recibido,
        name="pedido_recibido",
    ),
        path(
        "pedido/<int:pk>/pago/",
        views.pago_pendiente,
        name="pago_pendiente",
    ),
    path(
        "pedido/<int:pk>/pagar/",
        views.iniciar_pago_webpay,
        name="iniciar_pago",
    ),
    path(
        "pedido/<int:pk>/cancelar/",
        views.cancelar_pendiente,
        name="cancelar_pendiente",
    ),
    path(
        "webpay/retorno/",
        views.retorno_webpay,
        name="retorno_webpay",
    ),
    path(
        "pago/error/",
        views.pago_error,
        name="pago_error",
    ),
    path(
        "pago/<str:buy_order>/",
        views.resultado_pago,
        name="resultado_pago",
    ),
]