from django.contrib.auth import views as auth_views
from django.urls import path

from . import views


app_name = "cuentas"

urlpatterns = [
    path(
        "registro/",
        views.registro,
        name="registro",
    ),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="cuentas/login.html",
        ),
        name="login",
    ),
    path(
        "logout/",
        auth_views.LogoutView.as_view(),
        name="logout",
    ),

    path(
        "pedidos/",
        views.mis_pedidos,
        name="mis_pedidos",
    ),
    path(
        "pedidos/<int:pk>/",
        views.detalle_pedido,
        name="detalle_pedido",
    ),
]