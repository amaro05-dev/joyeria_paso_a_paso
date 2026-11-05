from django.urls import path
from . import views


app_name = "catalogo"

urlpatterns = [
    path("", views.catalogo, name="catalogo"),
    path("producto/<int:pk>/", views.detalle_producto, name="detalle_producto"),
    path("categoria/<int:pk>/",views.productos_por_categoria,name="productos_por_categoria",),
]