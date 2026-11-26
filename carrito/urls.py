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
]