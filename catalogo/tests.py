from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.urls import reverse 
from uuid import uuid4

from unittest.mock import MagicMock, patch

from .models import Categoria, DetallePedido, Pedido, Producto, Pago

from unittest.mock import patch

from .services import (
    ErrorCheckout,
    confirmar_checkout,
    crear_pedido_desde_carrito,
)

from catalogo import pagos
from catalogo.pagos import ErrorPago



class ProductoModelTests(TestCase):
    def setUp(self):
        self.categoria = Categoria.objects.create(
            nombre="Categoría de prueba",
            activa=True,
        )

    def test_validacion_rechaza_precio_negativo(self):
        producto = Producto(
            categoria=self.categoria,
            nombre="Producto inválido",
            precio=Decimal("-100.00"),
            stock=1,
        )

        with self.assertRaises(ValidationError) as error:
            producto.full_clean()

        self.assertIn("precio", error.exception.message_dict)

    def test_base_de_datos_rechaza_precio_negativo(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Producto.objects.create(
                    categoria=self.categoria,
                    nombre="Producto inválido",
                    precio=Decimal("-100.00"),
                    stock=1,
                )

        self.assertEqual(Producto.objects.count(), 0)

    def test_categoria_con_productos_no_se_puede_eliminar(self):
        producto = Producto.objects.create(
            categoria=self.categoria,
            nombre="Producto de prueba",
            precio=Decimal("1000.00"),
            stock=1,
        )

        with self.assertRaises(ProtectedError):
            self.categoria.delete()

        self.assertTrue(
            Categoria.objects.filter(pk=self.categoria.pk).exists()
        )
        self.assertTrue(
            Producto.objects.filter(pk=producto.pk).exists()
        )

class CatalogoViewsTests(TestCase):
    def setUp(self):
        self.categoria_activa = Categoria.objects.create(
            nombre="Categoría visible",
            activa=True,
        )

        self.categoria_inactiva = Categoria.objects.create(
            nombre="Categoría oculta",
            activa=False,
        )

        self.producto_visible = Producto.objects.create(
            categoria=self.categoria_activa,
            nombre="Producto público",
            precio=Decimal("1000.00"),
            stock=5,
            activo=True,
        )

        self.producto_inactivo = Producto.objects.create(
            categoria=self.categoria_activa,
            nombre="Producto desactivado",
            precio=Decimal("2000.00"),
            stock=5,
            activo=False,
        )

        self.producto_categoria_inactiva = Producto.objects.create(
            categoria=self.categoria_inactiva,
            nombre="Producto de categoría oculta",
            precio=Decimal("3000.00"),
            stock=5,
            activo=True,
        )

    def test_catalogo_muestra_solo_productos_publicos(self):
        respuesta = self.client.get(
            reverse("catalogo:catalogo")
        )

        self.assertContains(
            respuesta,
            self.producto_visible.nombre,
        )

        self.assertNotContains(
            respuesta,
            self.producto_inactivo.nombre,
        )

        self.assertNotContains(
            respuesta,
            self.producto_categoria_inactiva.nombre,
        )

        self.assertTemplateUsed(
            respuesta,
            "catalogo/catalogo.html",
        )

    def test_detalle_de_producto_visible_responde_200(self):
        respuesta = self.client.get(
            reverse(
                "catalogo:detalle_producto",
                kwargs={"pk": self.producto_visible.pk},
            )
        )

        self.assertContains(
            respuesta,
            self.producto_visible.nombre,
        )

        self.assertTemplateUsed(
            respuesta,
            "catalogo/detalle_producto.html",
        )

    def test_detalle_de_producto_inactivo_responde_404(self):
        respuesta = self.client.get(
            reverse(
                "catalogo:detalle_producto",
                kwargs={"pk": self.producto_inactivo.pk},
            )
        )

        self.assertEqual(respuesta.status_code, 404)

    def test_detalle_de_categoria_inactiva_responde_404(self):
        respuesta = self.client.get(
            reverse(
                "catalogo:detalle_producto",
                kwargs={
                    "pk": self.producto_categoria_inactiva.pk,
                },
            )
        )

        self.assertEqual(respuesta.status_code, 404)


class CatalogoFiltrosTests(TestCase):
    def setUp(self):
        self.categoria = Categoria.objects.create(
            nombre="Anillos",
            activa=True,
        )

        self.anillo = Producto.objects.create(
            categoria=self.categoria,
            nombre="Anillo de plata",
            descripcion="Pieza artesanal.",
            precio=Decimal("20000.00"),
            stock=5,
            activo=True,
        )

        self.aro = Producto.objects.create(
            categoria=self.categoria,
            nombre="Aro sencillo",
            descripcion="Fabricado en plata.",
            precio=Decimal("10000.00"),
            stock=5,
            activo=True,
        )

        self.pulsera = Producto.objects.create(
            categoria=self.categoria,
            nombre="Pulsera dorada",
            descripcion="Acabado brillante.",
            precio=Decimal("30000.00"),
            stock=5,
            activo=True,
        )

        self.url = reverse("catalogo:catalogo")

    def test_busqueda_encuentra_nombre_y_descripcion(self):
        respuesta = self.client.get(
            self.url,
            {"q": "PLATA"},
        )

        self.assertEqual(respuesta.status_code, 200)

        productos = list(
            respuesta.context["productos"]
        )

        self.assertEqual(
            productos,
            [self.anillo, self.aro],
        )

    def test_busqueda_sin_coincidencias(self):
        respuesta = self.client.get(
            self.url,
            {"q": "zzzzzz"},
        )

        self.assertEqual(
            list(respuesta.context["productos"]),
            [],
        )

        self.assertContains(
            respuesta,
            "No encontramos productos con esa búsqueda.",
        )

    def test_ordena_por_precio_menor_a_mayor(self):
        respuesta = self.client.get(
            self.url,
            {"orden": "precio_asc"},
        )

        self.assertEqual(respuesta.status_code, 200)

        self.assertEqual(
            list(respuesta.context["productos"]),
            [self.aro, self.anillo, self.pulsera],
        )

    def test_ordena_por_precio_mayor_a_menor(self):
        respuesta = self.client.get(
            self.url,
            {"orden": "precio_desc"},
        )

        self.assertEqual(respuesta.status_code, 200)

        self.assertEqual(
            list(respuesta.context["productos"]),
            [self.pulsera, self.anillo, self.aro],
        )

    def test_orden_desconocido_usa_nombre(self):
        respuesta = self.client.get(
            self.url,
            {"orden": "opcion_inexistente"},
        )

        self.assertEqual(respuesta.status_code, 200)

        self.assertEqual(
            respuesta.context["orden"],
            "nombre",
        )

        self.assertEqual(
            list(respuesta.context["productos"]),
            [self.anillo, self.aro, self.pulsera],
        )

class CatalogoPaginacionTests(TestCase):
    def setUp(self):
        self.categoria = Categoria.objects.create(
            nombre="Categoría de paginación",
            activa=True,
        )

        self.productos = []

        for numero in range(1, 9):
            producto = Producto.objects.create(
                categoria=self.categoria,
                nombre=f"Producto {numero:02d}",
                descripcion="Producto de prueba.",
                precio=Decimal(numero * 1000),
                stock=5,
                activo=True,
            )
            self.productos.append(producto)

        self.url = reverse("catalogo:catalogo")

    def test_primera_pagina_muestra_seis_productos(self):
        respuesta = self.client.get(self.url)

        self.assertEqual(respuesta.status_code, 200)

        pagina = respuesta.context["pagina"]

        self.assertEqual(pagina.number, 1)
        self.assertEqual(pagina.paginator.count, 8)
        self.assertEqual(pagina.paginator.num_pages, 2)

        self.assertEqual(
            list(pagina),
            self.productos[:6],
        )

        self.assertTrue(pagina.has_next())
        self.assertFalse(pagina.has_previous())

    def test_segunda_pagina_muestra_productos_restantes(self):
        respuesta = self.client.get(
            self.url,
            {"page": 2},
        )

        self.assertEqual(respuesta.status_code, 200)

        pagina = respuesta.context["pagina"]

        self.assertEqual(pagina.number, 2)

        self.assertEqual(
            list(pagina),
            self.productos[6:],
        )

        self.assertFalse(pagina.has_next())
        self.assertTrue(pagina.has_previous())

    def test_pagina_no_numerica_muestra_la_primera(self):
        respuesta = self.client.get(
            self.url,
            {"page": "abc"},
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.context["pagina"].number,
            1,
        )

    def test_pagina_fuera_de_rango_muestra_la_ultima(self):
        respuesta = self.client.get(
            self.url,
            {"page": 999},
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.context["pagina"].number,
            2,
        )

    def test_segunda_pagina_aplica_busqueda_y_orden(self):
        Producto.objects.create(
            categoria=self.categoria,
            nombre="Otro artículo",
            descripcion="Sin coincidencia.",
            precio=Decimal("50000.00"),
            stock=5,
            activo=True,
        )

        respuesta = self.client.get(
            self.url,
            {
                "q": "Producto",
                "orden": "precio_desc",
                "page": 2,
            },
        )

        self.assertEqual(respuesta.status_code, 200)

        pagina = respuesta.context["pagina"]

        self.assertEqual(pagina.number, 2)
        self.assertEqual(pagina.paginator.count, 8)

        self.assertEqual(
            list(pagina),
            [self.productos[1], self.productos[0]],
        )

        self.assertEqual(
            respuesta.context["busqueda"],
            "Producto",
        )
        self.assertEqual(
            respuesta.context["orden"],
            "precio_desc",
        )

class CategoriaViewsTests(TestCase):
    def setUp(self):
        self.anillos = Categoria.objects.create(
            nombre="Anillos",
            activa=True,
        )

        self.collares = Categoria.objects.create(
            nombre="Collares",
            activa=True,
        )

        self.categoria_inactiva = Categoria.objects.create(
            nombre="Categoría oculta",
            activa=False,
        )

        self.anillo = Producto.objects.create(
            categoria=self.anillos,
            nombre="Anillo de plata",
            precio=Decimal("20000.00"),
            stock=5,
            activo=True,
        )

        self.collar = Producto.objects.create(
            categoria=self.collares,
            nombre="Collar de plata",
            precio=Decimal("30000.00"),
            stock=5,
            activo=True,
        )

        self.anillo_inactivo = Producto.objects.create(
            categoria=self.anillos,
            nombre="Anillo desactivado",
            precio=Decimal("15000.00"),
            stock=5,
            activo=False,
        )

        self.url_anillos = reverse(
            "catalogo:productos_por_categoria",
            kwargs={"pk": self.anillos.pk},
        )

    def test_categoria_muestra_solo_sus_productos_activos(self):
        respuesta = self.client.get(self.url_anillos)

        self.assertEqual(respuesta.status_code, 200)

        self.assertEqual(
            list(respuesta.context["productos"]),
            [self.anillo],
        )

        self.assertEqual(
            respuesta.context["categoria"],
            self.anillos,
        )

        self.assertTemplateUsed(
            respuesta,
            "catalogo/productos_por_categoria.html",
        )

    def test_busqueda_no_incluye_productos_de_otra_categoria(self):
        respuesta = self.client.get(
            self.url_anillos,
            {"q": "plata"},
        )

        self.assertEqual(respuesta.status_code, 200)

        self.assertEqual(
            list(respuesta.context["productos"]),
            [self.anillo],
        )

    def test_categoria_inactiva_responde_404(self):
        url = reverse(
            "catalogo:productos_por_categoria",
            kwargs={"pk": self.categoria_inactiva.pk},
        )

        respuesta = self.client.get(url)

        self.assertEqual(respuesta.status_code, 404)


class CatalogoStockTests(TestCase):
    def setUp(self):
        self.categoria = Categoria.objects.create(
            nombre="Anillos",
            activa=True,
        )

        self.categoria_oculta = Categoria.objects.create(
            nombre="Categoría oculta",
            activa=False,
        )

        self.con_stock = Producto.objects.create(
            categoria=self.categoria,
            nombre="Anillo con existencias",
            precio=Decimal("10000.00"),
            stock=5,
            activo=True,
        )

        self.sin_stock = Producto.objects.create(
            categoria=self.categoria,
            nombre="Anillo agotado",
            precio=Decimal("20000.00"),
            stock=0,
            activo=True,
        )

        self.inactivo = Producto.objects.create(
            categoria=self.categoria,
            nombre="Anillo desactivado",
            precio=Decimal("30000.00"),
            stock=10,
            activo=False,
        )

        self.de_categoria_oculta = Producto.objects.create(
            categoria=self.categoria_oculta,
            nombre="Anillo de categoría oculta",
            precio=Decimal("40000.00"),
            stock=10,
            activo=True,
        )

        self.url_catalogo = reverse("catalogo:catalogo")

        self.url_categoria = reverse(
            "catalogo:productos_por_categoria",
            kwargs={"pk": self.categoria.pk},
        )

    def test_sin_filtro_incluye_productos_agotados(self):
        respuesta = self.client.get(self.url_catalogo)

        self.assertEqual(respuesta.status_code, 200)

        self.assertCountEqual(
            list(respuesta.context["productos"]),
            [self.con_stock, self.sin_stock],
        )

        self.assertFalse(
            respuesta.context["solo_disponibles"]
        )

    def test_filtro_muestra_solo_productos_publicos_con_stock(self):
        respuesta = self.client.get(
            self.url_catalogo,
            {"disponibles": "1"},
        )

        self.assertEqual(respuesta.status_code, 200)

        self.assertEqual(
            list(respuesta.context["productos"]),
            [self.con_stock],
        )

        self.assertTrue(
            respuesta.context["solo_disponibles"]
        )

    def test_filtro_funciona_dentro_de_categoria(self):
        respuesta = self.client.get(
            self.url_categoria,
            {"disponibles": "1"},
        )

        self.assertEqual(respuesta.status_code, 200)

        self.assertEqual(
            list(respuesta.context["productos"]),
            [self.con_stock],
        )

        self.assertTrue(
            respuesta.context["solo_disponibles"]
        )

    def test_valor_distinto_de_uno_no_activa_filtro(self):
        respuesta = self.client.get(
            self.url_catalogo,
            {"disponibles": "0"},
        )

        self.assertEqual(respuesta.status_code, 200)

        self.assertCountEqual(
            list(respuesta.context["productos"]),
            [self.con_stock, self.sin_stock],
        )

        self.assertFalse(
            respuesta.context["solo_disponibles"]
        )

class CatalogoStockPaginacionTests(TestCase):
    def setUp(self):
        self.categoria = Categoria.objects.create(
            nombre="Aretes",
            activa=True,
        )

        self.url = reverse("catalogo:catalogo")

        self.con_stock = Producto.objects.create(
            categoria=self.categoria,
            nombre="Arete con existencias",
            precio=Decimal("10000.00"),
            stock=5,
            activo=True,
        )

        self.sin_stock = Producto.objects.create(
            categoria=self.categoria,
            nombre="Arete agotado",
            precio=Decimal("20000.00"),
            stock=0,
            activo=True,
        )

        # Crea 10 productos con stock para superar el límite de 12 por página
        for numero in range(1, 11):
            Producto.objects.create(
                categoria=self.categoria,
                nombre=f"Arete de prueba {numero}",
                precio=Decimal(f"{1000 + numero}.00"),
                stock=numero,
                activo=True,
            )

    def test_paginacion_conserva_filtro_stock(self):
        respuesta = self.client.get(
            self.url,
            {"disponibles": "1"},
        )

        self.assertEqual(respuesta.status_code, 200)

        self.assertTrue(
            respuesta.context["solo_disponibles"]
        )

        self.assertTrue(
            respuesta.context["pagina"].has_next()
        )

        self.assertContains(
            respuesta,
            "disponibles=1",
        )

        respuesta_pagina_2 = self.client.get(
            self.url,
            {
                "disponibles": "1",
                "page": 2,
            },
        )

        self.assertEqual(respuesta_pagina_2.status_code, 200)

        self.assertTrue(
            respuesta_pagina_2.context["solo_disponibles"]
        )

        self.assertContains(
            respuesta_pagina_2,
            "disponibles=1",
        )

        self.assertNotContains(
            respuesta_pagina_2,
            self.sin_stock.nombre,
        )

    def test_paginacion_sin_filtro_muestra_agotados(self):
        respuesta = self.client.get(self.url)

        self.assertEqual(respuesta.status_code, 200)

        self.assertFalse(
            respuesta.context["solo_disponibles"]
        )

        self.assertContains(
            respuesta,
            self.sin_stock.nombre,
        )

class PedidoModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.categoria = Categoria.objects.create(
            nombre="Anillos",
            activa=True,
        )

        cls.producto = Producto.objects.create(
            categoria=cls.categoria,
            nombre="Anillo de plata",
            precio=Decimal("12000.00"),
            stock=10,
            activo=True,
        )

        cls.otro_producto = Producto.objects.create(
            categoria=cls.categoria,
            nombre="Anillo sencillo",
            precio=Decimal("8500.00"),
            stock=10,
            activo=True,
        )

        cls.usuario = get_user_model().objects.create_user(
            username="cliente_pedidos",
            email="cliente@example.com",
            password=None,
        )

    def crear_pedido(self, **cambios):
        datos = {
            "nombre_comprador": "Cliente de prueba",
            "email": "comprador@example.com",
            "telefono": "+56912345678",
            "empresa_envio": Pedido.EmpresaEnvio.STARKEN,
            "region": "Región Metropolitana",
            "comuna": "Santiago",
            "sucursal_envio": "Sucursal de prueba",
        }

        datos.update(cambios)

        return Pedido.objects.create(**datos)

    def crear_detalle(self, pedido, producto=None, **cambios):
        if producto is None:
            producto = self.producto

        datos = {
            "pedido": pedido,
            "producto": producto,
            "nombre_producto": producto.nombre,
            "precio_unitario": producto.precio,
            "cantidad": 2,
        }

        datos.update(cambios)

        return DetallePedido.objects.create(**datos)

    def test_pedido_invitado_no_requiere_usuario(self):
        pedido = self.crear_pedido()

        pedido.refresh_from_db()

        self.assertIsNone(pedido.usuario_id)
        self.assertEqual(
            pedido.nombre_comprador,
            "Cliente de prueba",
        )
        self.assertEqual(
            pedido.email,
            "comprador@example.com",
        )

    def test_pedido_puede_asociarse_a_usuario(self):
        pedido = self.crear_pedido(usuario=self.usuario)

        self.assertEqual(
            pedido.usuario_id,
            self.usuario.pk,
        )
        self.assertTrue(
            self.usuario.pedidos.filter(pk=pedido.pk).exists()
        )

    def test_pedido_nace_en_estado_pendiente(self):
        pedido = self.crear_pedido()

        self.assertEqual(
            pedido.estado,
            Pedido.Estado.PENDIENTE,
        )

    def test_pedido_guarda_fechas(self):
        pedido = self.crear_pedido()

        self.assertIsNotNone(pedido.creado)
        self.assertIsNotNone(pedido.actualizado)

    def test_eliminar_usuario_conserva_pedido_y_datos(self):
        pedido = self.crear_pedido(usuario=self.usuario)
        detalle = self.crear_detalle(pedido)

        self.usuario.delete()

        pedido.refresh_from_db()

        self.assertIsNone(pedido.usuario_id)
        self.assertEqual(
            pedido.nombre_comprador,
            "Cliente de prueba",
        )
        self.assertEqual(
            pedido.email,
            "comprador@example.com",
        )
        self.assertTrue(
            DetallePedido.objects.filter(pk=detalle.pk).exists()
        )

    def test_cambiar_usuario_no_modifica_datos_del_comprador(self):
        pedido = self.crear_pedido(usuario=self.usuario)

        self.usuario.first_name = "Nombre nuevo"
        self.usuario.email = "nuevo@example.com"
        self.usuario.save(
            update_fields=["first_name", "email"],
        )

        pedido.refresh_from_db()

        self.assertEqual(
            pedido.nombre_comprador,
            "Cliente de prueba",
        )
        self.assertEqual(
            pedido.email,
            "comprador@example.com",
        )

    def test_total_sin_detalles_es_cero_decimal(self):
        pedido = self.crear_pedido()

        self.assertEqual(
            pedido.total,
            Decimal("0.00"),
        )
        self.assertIsInstance(pedido.total, Decimal)

    def test_subtotal_utiliza_precio_guardado_y_cantidad(self):
        pedido = self.crear_pedido()

        detalle = self.crear_detalle(
            pedido,
            precio_unitario=Decimal("12345.67"),
            cantidad=3,
        )

        self.assertEqual(
            detalle.subtotal,
            Decimal("37037.01"),
        )

    def test_total_suma_subtotales_del_pedido(self):
        pedido = self.crear_pedido()

        self.crear_detalle(
            pedido,
            cantidad=2,
        )
        self.crear_detalle(
            pedido,
            producto=self.otro_producto,
            cantidad=3,
        )

        self.assertEqual(
            pedido.total,
            Decimal("49500.00"),
        )

    def test_total_no_incluye_detalles_de_otro_pedido(self):
        pedido = self.crear_pedido()
        otro_pedido = self.crear_pedido()

        self.crear_detalle(pedido, cantidad=2)
        self.crear_detalle(otro_pedido, cantidad=5)

        self.assertEqual(
            pedido.total,
            Decimal("24000.00"),
        )
        self.assertEqual(
            otro_pedido.total,
            Decimal("60000.00"),
        )

    def test_cambiar_producto_conserva_nombre_y_precio_historicos(self):
        pedido = self.crear_pedido()
        detalle = self.crear_detalle(pedido, cantidad=2)

        self.producto.nombre = "Nombre nuevo del catálogo"
        self.producto.precio = Decimal("20000.00")
        self.producto.save(
            update_fields=["nombre", "precio"],
        )

        detalle.refresh_from_db()

        self.assertEqual(
            detalle.nombre_producto,
            "Anillo de plata",
        )
        self.assertEqual(
            detalle.precio_unitario,
            Decimal("12000.00"),
        )
        self.assertEqual(
            detalle.subtotal,
            Decimal("24000.00"),
        )
        self.assertEqual(
            pedido.total,
            Decimal("24000.00"),
        )

    def test_no_se_puede_eliminar_producto_con_detalles(self):
        pedido = self.crear_pedido()
        detalle = self.crear_detalle(pedido)

        with self.assertRaises(ProtectedError):
            self.producto.delete()

        self.assertTrue(
            Producto.objects.filter(pk=self.producto.pk).exists()
        )
        self.assertTrue(
            DetallePedido.objects.filter(pk=detalle.pk).exists()
        )

    def test_base_de_datos_rechaza_precio_unitario_negativo(self):
        pedido = self.crear_pedido()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.crear_detalle(
                    pedido,
                    precio_unitario=Decimal("-100.00"),
                )

        self.assertEqual(pedido.detalles.count(), 0)

    def test_base_de_datos_rechaza_cantidad_cero(self):
        pedido = self.crear_pedido()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.crear_detalle(
                    pedido,
                    cantidad=0,
                )

        self.assertEqual(pedido.detalles.count(), 0)

    def test_base_de_datos_rechaza_cantidad_negativa(self):
        pedido = self.crear_pedido()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.crear_detalle(
                    pedido,
                    cantidad=-1,
                )

        self.assertEqual(pedido.detalles.count(), 0)

    def test_base_de_datos_rechaza_producto_repetido_en_pedido(self):
        pedido = self.crear_pedido()
        self.crear_detalle(pedido)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.crear_detalle(pedido)

        self.assertEqual(pedido.detalles.count(), 1)

    def test_mismo_producto_puede_estar_en_distintos_pedidos(self):
        pedido = self.crear_pedido()
        otro_pedido = self.crear_pedido()

        self.crear_detalle(pedido)
        self.crear_detalle(otro_pedido)

        self.assertEqual(
            DetallePedido.objects.filter(
                producto=self.producto,
            ).count(),
            2,
        )

    def test_crear_detalle_no_descuenta_stock_automaticamente(self):
        pedido = self.crear_pedido()
        self.crear_detalle(pedido, cantidad=2)

        self.producto.refresh_from_db()

        self.assertEqual(self.producto.stock, 10)

    def test_validacion_rechaza_email_invalido(self):
        pedido = self.crear_pedido()

        pedido.email = "correo-invalido"

        with self.assertRaises(ValidationError) as error:
            pedido.full_clean()

        self.assertIn(
            "email",
            error.exception.message_dict,
        )

    def test_validacion_rechaza_empresa_envio_invalida(self):
        pedido = self.crear_pedido()

        pedido.empresa_envio = "empresa_inexistente"

        with self.assertRaises(ValidationError) as error:
            pedido.full_clean()

        self.assertIn(
            "empresa_envio",
            error.exception.message_dict,
        )

    def test_validacion_exige_datos_del_comprador_y_despacho(self):
        pedido = self.crear_pedido()

        campos_obligatorios = [
            "nombre_comprador",
            "email",
            "telefono",
            "empresa_envio",
            "region",
            "comuna",
            "sucursal_envio",
        ]

        for campo in campos_obligatorios:
            with self.subTest(campo=campo):
                valor_original = getattr(pedido, campo)
                setattr(pedido, campo, "")

                with self.assertRaises(ValidationError) as error:
                    pedido.full_clean()

                self.assertIn(
                    campo,
                    error.exception.message_dict,
                )

                setattr(pedido, campo, valor_original)


class CrearPedidoServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.categoria = Categoria.objects.create(
            nombre="Anillos checkout",
            activa=True,
        )

        cls.producto = Producto.objects.create(
            categoria=cls.categoria,
            nombre="Anillo de plata",
            precio=Decimal("12000.00"),
            stock=5,
            activo=True,
        )

        cls.otro_producto = Producto.objects.create(
            categoria=cls.categoria,
            nombre="Anillo sencillo",
            precio=Decimal("8500.00"),
            stock=3,
            activo=True,
        )

        cls.usuario = get_user_model().objects.create_user(
            username="cliente_checkout",
            email="cliente@example.com",
            password=None,
        )

    def setUp(self):
        self.datos = {
            "nombre_comprador": "Cliente de prueba",
            "email": "comprador@example.com",
            "telefono": "+56912345678",
            "empresa_envio": Pedido.EmpresaEnvio.STARKEN,
            "region": "Región Metropolitana",
            "comuna": "Santiago",
            "sucursal_envio": "Sucursal de prueba",
            "observaciones": "",
        }

        self.carrito = {
            str(self.producto.pk): 2,
        }

    def test_crea_pedido_de_invitado_y_descuenta_stock(self):
        pedido = crear_pedido_desde_carrito(
            carrito=self.carrito,
            datos=self.datos,
        )

        self.producto.refresh_from_db()
        detalle = pedido.detalles.get()

        self.assertIsNone(pedido.usuario_id)
        self.assertEqual(
            pedido.estado,
            Pedido.Estado.PENDIENTE,
        )
        self.assertEqual(
            pedido.email,
            "comprador@example.com",
        )
        self.assertEqual(detalle.producto_id, self.producto.pk)
        self.assertEqual(detalle.nombre_producto, "Anillo de plata")
        self.assertEqual(
            detalle.precio_unitario,
            Decimal("12000.00"),
        )
        self.assertEqual(detalle.cantidad, 2)
        self.assertEqual(pedido.total, Decimal("24000.00"))
        self.assertEqual(self.producto.stock, 3)

    def test_asocia_pedido_al_usuario_autenticado(self):
        pedido = crear_pedido_desde_carrito(
            carrito=self.carrito,
            datos=self.datos,
            usuario=self.usuario,
        )

        self.assertEqual(pedido.usuario_id, self.usuario.pk)

    def test_utiliza_precio_actual_y_no_precio_enviado(self):
        self.producto.precio = Decimal("13500.00")
        self.producto.save(update_fields=["precio"])

        datos = {
            **self.datos,
            "precio_unitario": "1.00",
            "estado": Pedido.Estado.ENVIADO,
            "usuario": self.usuario.pk,
        }

        pedido = crear_pedido_desde_carrito(
            carrito=self.carrito,
            datos=datos,
        )

        detalle = pedido.detalles.get()

        self.assertEqual(
            detalle.precio_unitario,
            Decimal("13500.00"),
        )
        self.assertEqual(pedido.total, Decimal("27000.00"))
        self.assertEqual(pedido.estado, Pedido.Estado.PENDIENTE)
        self.assertIsNone(pedido.usuario_id)

    def test_rechaza_carrito_vacio(self):
        with self.assertRaises(ErrorCheckout):
            crear_pedido_desde_carrito(
                carrito={},
                datos=self.datos,
            )

        self.assertEqual(Pedido.objects.count(), 0)
        self.assertEqual(DetallePedido.objects.count(), 0)

    def test_rechaza_stock_insuficiente_sin_crear_pedido(self):
        carrito = {
            str(self.producto.pk): 2,
            str(self.otro_producto.pk): 4,
        }

        with self.assertRaises(ErrorCheckout):
            crear_pedido_desde_carrito(
                carrito=carrito,
                datos=self.datos,
            )

        self.producto.refresh_from_db()
        self.otro_producto.refresh_from_db()

        self.assertEqual(Pedido.objects.count(), 0)
        self.assertEqual(DetallePedido.objects.count(), 0)
        self.assertEqual(self.producto.stock, 5)
        self.assertEqual(self.otro_producto.stock, 3)

    def test_rechaza_producto_inactivo(self):
        self.producto.activo = False
        self.producto.save(update_fields=["activo"])

        with self.assertRaises(ErrorCheckout):
            crear_pedido_desde_carrito(
                carrito=self.carrito,
                datos=self.datos,
            )

        self.producto.refresh_from_db()

        self.assertEqual(Pedido.objects.count(), 0)
        self.assertEqual(self.producto.stock, 5)

    def test_rechaza_categoria_inactiva(self):
        self.categoria.activa = False
        self.categoria.save(update_fields=["activa"])

        with self.assertRaises(ErrorCheckout):
            crear_pedido_desde_carrito(
                carrito=self.carrito,
                datos=self.datos,
            )

        self.assertEqual(Pedido.objects.count(), 0)

    def test_rechaza_producto_inexistente(self):
        producto_id = self.otro_producto.pk
        self.otro_producto.delete()

        with self.assertRaises(ErrorCheckout):
            crear_pedido_desde_carrito(
                carrito={str(producto_id): 1},
                datos=self.datos,
            )

        self.assertEqual(Pedido.objects.count(), 0)

    def test_rechaza_cantidades_invalidas(self):
        for cantidad in [0, -1, "2", 1.5, True, None]:
            with self.subTest(cantidad=cantidad):
                with self.assertRaises(ErrorCheckout):
                    crear_pedido_desde_carrito(
                        carrito={
                            str(self.producto.pk): cantidad,
                        },
                        datos=self.datos,
                    )

                self.assertEqual(Pedido.objects.count(), 0)

        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 5)

    def test_rechaza_datos_invalidos_sin_descontar_stock(self):
        datos = {
            **self.datos,
            "email": "correo-invalido",
        }

        with self.assertRaises(ErrorCheckout):
            crear_pedido_desde_carrito(
                carrito=self.carrito,
                datos=datos,
            )

        self.producto.refresh_from_db()

        self.assertEqual(Pedido.objects.count(), 0)
        self.assertEqual(self.producto.stock, 5)

    def test_error_al_descontar_revierte_pedido_y_detalles(self):
        with patch(
            "catalogo.services.Producto.objects.filter",
            side_effect=RuntimeError("Fallo simulado"),
        ):
            with self.assertRaises(RuntimeError):
                crear_pedido_desde_carrito(
                    carrito=self.carrito,
                    datos=self.datos,
                )

        self.producto.refresh_from_db()

        self.assertEqual(Pedido.objects.count(), 0)
        self.assertEqual(DetallePedido.objects.count(), 0)
        self.assertEqual(self.producto.stock, 5)

    def test_no_modifica_el_diccionario_del_carrito(self):
        carrito_original = self.carrito.copy()

        crear_pedido_desde_carrito(
            carrito=self.carrito,
            datos=self.datos,
        )

        self.assertEqual(self.carrito, carrito_original)

class CheckoutIdempotenciaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.categoria = Categoria.objects.create(
            nombre="Categoría checkout",
            activa=True,
        )

        cls.producto = Producto.objects.create(
            categoria=cls.categoria,
            nombre="Anillo checkout",
            precio=Decimal("12000.00"),
            stock=10,
            activo=True,
        )

    def setUp(self):
        self.clave = uuid4()

        self.carrito = {
            str(self.producto.pk): 2,
        }

        self.datos = {
            "nombre_comprador": "Cliente de prueba",
            "email": "comprador@example.com",
            "telefono": "+56912345678",
            "empresa_envio": Pedido.EmpresaEnvio.STARKEN,
            "region": "Región Metropolitana",
            "comuna": "Santiago",
            "sucursal_envio": "Sucursal de prueba",
            "observaciones": "",
        }

    def test_repetir_clave_devuelve_el_mismo_pedido(self):
        primer_pedido = confirmar_checkout(
            clave_checkout=self.clave,
            carrito=self.carrito,
            datos=self.datos,
        )

        segundo_pedido = confirmar_checkout(
            clave_checkout=self.clave,
            carrito=self.carrito,
            datos=self.datos,
        )

        self.producto.refresh_from_db()

        self.assertEqual(
            primer_pedido.pk,
            segundo_pedido.pk,
        )
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(DetallePedido.objects.count(), 1)
        self.assertEqual(self.producto.stock, 8)
        self.assertEqual(
            primer_pedido.clave_checkout,
            self.clave,
        )

    def test_reenvio_recupera_pedido_aunque_carrito_este_vacio(self):
        primer_pedido = confirmar_checkout(
            clave_checkout=self.clave,
            carrito=self.carrito,
            datos=self.datos,
        )

        segundo_pedido = confirmar_checkout(
            clave_checkout=self.clave,
            carrito={},
            datos=self.datos,
        )

        self.producto.refresh_from_db()

        self.assertEqual(
            primer_pedido.pk,
            segundo_pedido.pk,
        )
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(self.producto.stock, 8)

    def test_claves_distintas_permiten_compras_distintas(self):
        primer_pedido = confirmar_checkout(
            clave_checkout=self.clave,
            carrito=self.carrito,
            datos=self.datos,
        )

        segundo_pedido = confirmar_checkout(
            clave_checkout=uuid4(),
            carrito=self.carrito,
            datos=self.datos,
        )

        self.producto.refresh_from_db()

        self.assertNotEqual(
            primer_pedido.pk,
            segundo_pedido.pk,
        )
        self.assertEqual(Pedido.objects.count(), 2)
        self.assertEqual(self.producto.stock, 6)

    def test_clave_invalida_no_crea_pedido(self):
        with self.assertRaises(ErrorCheckout):
            confirmar_checkout(
                clave_checkout="clave-invalida",
                carrito=self.carrito,
                datos=self.datos,
            )

        self.producto.refresh_from_db()

        self.assertEqual(Pedido.objects.count(), 0)
        self.assertEqual(self.producto.stock, 10)

    def test_base_de_datos_rechaza_clave_repetida(self):
        confirmar_checkout(
            clave_checkout=self.clave,
            carrito=self.carrito,
            datos=self.datos,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                crear_pedido_desde_carrito(
                    carrito=self.carrito,
                    datos=self.datos,
                    clave_checkout=self.clave,
                )

        self.producto.refresh_from_db()

        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(DetallePedido.objects.count(), 1)
        self.assertEqual(self.producto.stock, 8)

class PedidoEstadoTests(TestCase):
    def crear_pedido(self, estado=Pedido.Estado.PENDIENTE):
        return Pedido.objects.create(
            nombre_comprador="Cliente de prueba",
            email="cliente@example.com",
            telefono="+56912345678",
            empresa_envio=Pedido.EmpresaEnvio.STARKEN,
            region="Región Metropolitana",
            comuna="Santiago",
            sucursal_envio="Sucursal de prueba",
            estado=estado,
        )

    def ejecutar_accion(self, accion, pedidos):
        return self.client.post(
            reverse("admin:catalogo_pedido_changelist"),
            {
                "action": accion,
                "_selected_action": [p.pk for p in pedidos],
            },
            follow=True,
        )


    def test_pendiente_pasa_a_pagado(self):
        pedido = self.crear_pedido()

        pedido.cambiar_estado(Pedido.Estado.PAGADO)

        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.PAGADO)

    def test_pagado_pasa_a_en_preparacion(self):
        pedido = self.crear_pedido(Pedido.Estado.PAGADO)

        pedido.cambiar_estado(Pedido.Estado.EN_PREPARACION)

        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.EN_PREPARACION)

    def test_en_preparacion_pasa_a_enviado(self):
        pedido = self.crear_pedido(Pedido.Estado.EN_PREPARACION)

        pedido.cambiar_estado(Pedido.Estado.ENVIADO)

        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.ENVIADO)

    def test_no_permite_saltar_estados(self):
        pedido = self.crear_pedido()

        with self.assertRaises(ValidationError):
            pedido.cambiar_estado(Pedido.Estado.ENVIADO)

        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.PENDIENTE)

    def test_enviado_es_estado_final(self):
        pedido = self.crear_pedido(Pedido.Estado.ENVIADO)

        with self.assertRaises(ValidationError):
            pedido.cambiar_estado(Pedido.Estado.EN_PREPARACION)

    def test_cancelado_es_estado_final(self):
        pedido = self.crear_pedido(Pedido.Estado.CANCELADO)

        with self.assertRaises(ValidationError):
            pedido.cambiar_estado(Pedido.Estado.PENDIENTE)


    def test_rechaza_estado_desconocido(self):
        pedido = self.crear_pedido()

        with self.assertRaises(ValidationError):
            pedido.cambiar_estado("inexistente")


    def crear_pedido_con_detalle(
        self,
        estado=Pedido.Estado.PENDIENTE,
        cantidad=2,
    ):
        categoria = Categoria.objects.create(
            nombre="Anillos cancelación",
            activa=True,
        )
        producto = Producto.objects.create(
            categoria=categoria,
            nombre="Anillo de prueba",
            precio=Decimal("10000.00"),
            stock=8,
            activo=True,
        )
        pedido = self.crear_pedido(estado)
        DetallePedido.objects.create(
            pedido=pedido,
            producto=producto,
            nombre_producto=producto.nombre,
            precio_unitario=producto.precio,
            cantidad=cantidad,
        )
        return pedido, producto

    def test_accion_del_admin_actualiza_estado(self):
        admin_user = get_user_model().objects.create_superuser(
            "admin_estados",
            "admin@example.com",
            "ClaveSegura-2026!",
        )
        self.client.force_login(admin_user)
        pedido = self.crear_pedido(Pedido.Estado.PAGADO)

        self.ejecutar_accion("marcar_en_preparacion", [pedido])

        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.EN_PREPARACION)

    def test_accion_omite_pedidos_con_transicion_invalida(self):
        admin_user = get_user_model().objects.create_superuser(
            "admin_estados_mixto",
            "admin2@example.com",
            "ClaveSegura-2026!",
        )
        self.client.force_login(admin_user)
        listo = self.crear_pedido(Pedido.Estado.EN_PREPARACION)
        pendiente = self.crear_pedido()

        self.ejecutar_accion("marcar_enviado", [listo, pendiente])

        listo.refresh_from_db()
        pendiente.refresh_from_db()
        self.assertEqual(listo.estado, Pedido.Estado.ENVIADO)
        self.assertEqual(pendiente.estado, Pedido.Estado.PENDIENTE)

    def test_staff_sin_permiso_no_puede_cambiar_estado(self):
        staff = get_user_model().objects.create_user(
            "staff_solo_lectura",
            "staff@example.com",
            "ClaveSegura-2026!",
            is_staff=True,
        )
        staff.user_permissions.add(
            Permission.objects.get(codename="view_pedido")
        )
        self.client.force_login(staff)
        pedido = self.crear_pedido(Pedido.Estado.PAGADO)

        self.ejecutar_accion("marcar_en_preparacion", [pedido])

        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.PAGADO)


    def test_cancelar_pendiente_devuelve_stock(self):
        pedido, producto = self.crear_pedido_con_detalle(cantidad=2)

        pedido.cancelar()

        pedido.refresh_from_db()
        producto.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.CANCELADO)
        self.assertEqual(producto.stock, 10)
    def test_no_cancela_pedido_pagado(self):
        pedido, producto = self.crear_pedido_con_detalle(
            estado=Pedido.Estado.PAGADO,
            cantidad=2,
        )

        with self.assertRaises(ValidationError):
            pedido.cancelar()

        producto.refresh_from_db()
        self.assertEqual(producto.stock, 8)

    def test_no_cancela_pedido_en_preparacion(self):
        pedido, producto = self.crear_pedido_con_detalle(
            estado=Pedido.Estado.EN_PREPARACION,
            cantidad=2,
        )

        with self.assertRaises(ValidationError):
            pedido.cancelar()

        producto.refresh_from_db()
        self.assertEqual(producto.stock, 8)

    def test_cancelar_dos_veces_no_duplica_stock(self):
        pedido, producto = self.crear_pedido_con_detalle(cantidad=2)
        pedido.cancelar()

        with self.assertRaises(ValidationError):
            pedido.cancelar()

        producto.refresh_from_db()
        self.assertEqual(producto.stock, 10)

    def test_no_cancela_pedido_enviado(self):
        pedido, producto = self.crear_pedido_con_detalle(
            estado=Pedido.Estado.ENVIADO,
            cantidad=2,
        )

        with self.assertRaises(ValidationError):
            pedido.cancelar()

        producto.refresh_from_db()
        self.assertEqual(producto.stock, 8)

    def test_accion_del_admin_cancela_y_devuelve_stock(self):
        admin_user = get_user_model().objects.create_superuser(
            "admin_cancelar",
            "admin3@example.com",
            "ClaveSegura-2026!",
        )
        self.client.force_login(admin_user)
        pedido, producto = self.crear_pedido_con_detalle(cantidad=2)

        self.ejecutar_accion("marcar_cancelado", [pedido])

        pedido.refresh_from_db()
        producto.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.Estado.CANCELADO)
        self.assertEqual(producto.stock, 10)


class PagoModelTests(TestCase):
    def crear_pedido(self):
        return Pedido.objects.create(
            nombre_comprador="Cliente de prueba",
            email="cliente@example.com",
            telefono="+56912345678",
            empresa_envio=Pedido.EmpresaEnvio.STARKEN,
            region="Región Metropolitana",
            comuna="Santiago",
            sucursal_envio="Sucursal de prueba",
        )

    def crear_pago(self, pedido, buy_order="OC-1", **cambios):
        datos = {
            "pedido": pedido,
            "buy_order": buy_order,
            "session_id": f"sesion-{buy_order}",
            "monto": 24990,
        }
        datos.update(cambios)
        return Pago.objects.create(**datos)

    def test_pago_nace_iniciado(self):
        pago = self.crear_pago(self.crear_pedido())

        self.assertEqual(pago.estado, Pago.Estado.INICIADO)
        self.assertIsNone(pago.token)

    def test_buy_order_es_unico(self):
        pedido = self.crear_pedido()
        self.crear_pago(pedido, "OC-1", estado=Pago.Estado.RECHAZADO)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.crear_pago(pedido, "OC-1", estado=Pago.Estado.RECHAZADO)

    def test_no_permite_dos_pagos_iniciados_por_pedido(self):
        pedido = self.crear_pedido()
        self.crear_pago(pedido, "OC-1")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.crear_pago(pedido, "OC-2")

    def test_permite_nuevo_intento_tras_pago_rechazado(self):
        pedido = self.crear_pedido()
        self.crear_pago(pedido, "OC-1", estado=Pago.Estado.RECHAZADO)

        self.crear_pago(pedido, "OC-2")

        self.assertEqual(pedido.pagos.count(), 2)

    def test_no_permite_dos_pagos_aprobados_por_pedido(self):
        pedido = self.crear_pedido()
        self.crear_pago(pedido, "OC-1", estado=Pago.Estado.APROBADO)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.crear_pago(
                    pedido,
                    "OC-2",
                    estado=Pago.Estado.APROBADO,
                )

    def test_rechaza_monto_cero(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.crear_pago(self.crear_pedido(), monto=0)

    def test_varios_pagos_pueden_tener_token_vacio(self):
        pedido = self.crear_pedido()

        self.crear_pago(pedido, "OC-1", estado=Pago.Estado.EXPIRADO)
        self.crear_pago(pedido, "OC-2", estado=Pago.Estado.ABORTADO)

        self.assertEqual(pedido.pagos.filter(token__isnull=True).count(), 2)

    def test_no_se_puede_borrar_pedido_con_pagos(self):
        pedido = self.crear_pedido()
        self.crear_pago(pedido)

        with self.assertRaises(ProtectedError):
            pedido.delete()


class PagosServicioTests(TestCase):
    def setUp(self):
        categoria = Categoria.objects.create(nombre="Anillos pagos", activa=True)
        self.producto = Producto.objects.create(
            categoria=categoria,
            nombre="Anillo de plata",
            precio=Decimal("10000.00"),
            stock=8,
            activo=True,
        )
        self.pedido = Pedido.objects.create(
            nombre_comprador="Cliente de prueba",
            email="cliente@example.com",
            telefono="+56912345678",
            empresa_envio=Pedido.EmpresaEnvio.STARKEN,
            region="Región Metropolitana",
            comuna="Santiago",
            sucursal_envio="Sucursal de prueba",
        )
        DetallePedido.objects.create(
            pedido=self.pedido,
            producto=self.producto,
            nombre_producto=self.producto.nombre,
            precio_unitario=self.producto.precio,
            cantidad=2,
        )

        parche = patch("catalogo.pagos._transaccion")
        self.transaccion = parche.start().return_value
        self.addCleanup(parche.stop)

        self.transaccion.create.return_value = {
            "token": "token-123",
            "url": "https://webpay.example/form",
        }

    def iniciar(self):
        return pagos.iniciar_pago(self.pedido, "http://testserver/retorno/")

    def respuesta(self, pago, **cambios):
        datos = {
            "amount": pago.monto,
            "status": "AUTHORIZED",
            "buy_order": pago.buy_order,
            "session_id": pago.session_id,
            "card_detail": {"card_number": "6623"},
            "authorization_code": "1213",
            "response_code": 0,
        }
        datos.update(cambios)
        return datos

    def test_iniciar_pago_crea_pago_con_token_y_monto(self):
        pago, url = self.iniciar()

        self.assertEqual(pago.estado, Pago.Estado.INICIADO)
        self.assertEqual(pago.token, "token-123")
        self.assertEqual(pago.monto, 20000)
        self.assertEqual(url, "https://webpay.example/form")

    def test_iniciar_pago_rechaza_pedido_no_pendiente(self):
        self.pedido.estado = Pedido.Estado.PAGADO
        self.pedido.save()

        with self.assertRaises(ErrorPago):
            self.iniciar()

    def test_nuevo_intento_expira_el_pago_anterior(self):
        primero, _ = self.iniciar()
        self.transaccion.create.return_value = {
            "token": "token-456",
            "url": "https://webpay.example/form",
        }

        segundo, _ = self.iniciar()

        primero.refresh_from_db()
        self.assertEqual(primero.estado, Pago.Estado.EXPIRADO)
        self.assertEqual(segundo.estado, Pago.Estado.INICIADO)

    def test_falla_de_transbank_deja_pedido_pendiente(self):
        self.transaccion.create.side_effect = RuntimeError("sin conexión")

        with self.assertRaises(ErrorPago):
            self.iniciar()

        self.pedido.refresh_from_db()
        pago = self.pedido.pagos.get()
        self.assertEqual(pago.estado, Pago.Estado.RECHAZADO)
        self.assertEqual(self.pedido.estado, Pedido.Estado.PENDIENTE)

    def test_retorno_aprobado_marca_pedido_pagado(self):
        pago, _ = self.iniciar()
        self.transaccion.commit.return_value = self.respuesta(pago)

        resultado = pagos.procesar_retorno({"token_ws": "token-123"})

        self.pedido.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertEqual(resultado.estado, Pago.Estado.APROBADO)
        self.assertEqual(resultado.ultimos_digitos, "6623")
        self.assertEqual(self.pedido.estado, Pedido.Estado.PAGADO)
        self.assertEqual(self.producto.stock, 8)

    def test_retorno_rechazado_cancela_y_devuelve_stock(self):
        pago, _ = self.iniciar()
        self.transaccion.commit.return_value = self.respuesta(
            pago,
            status="FAILED",
            response_code=-1,
        )

        resultado = pagos.procesar_retorno({"token_ws": "token-123"})

        self.pedido.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertEqual(resultado.estado, Pago.Estado.RECHAZADO)
        self.assertEqual(self.pedido.estado, Pedido.Estado.CANCELADO)
        self.assertEqual(self.producto.stock, 10)

    def test_retorno_repetido_no_vuelve_a_confirmar(self):
        pago, _ = self.iniciar()
        self.transaccion.commit.return_value = self.respuesta(pago)

        pagos.procesar_retorno({"token_ws": "token-123"})
        pagos.procesar_retorno({"token_ws": "token-123"})

        self.transaccion.commit.assert_called_once()

    def test_pago_abortado_cancela_y_devuelve_stock(self):
        self.iniciar()

        resultado = pagos.procesar_retorno({"TBK_TOKEN": "token-123"})

        self.pedido.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertEqual(resultado.estado, Pago.Estado.ABORTADO)
        self.assertEqual(self.pedido.estado, Pedido.Estado.CANCELADO)
        self.assertEqual(self.producto.stock, 10)

    def test_timeout_expira_pago_y_cancela_pedido(self):
        pago, _ = self.iniciar()

        resultado = pagos.procesar_retorno(
            {"TBK_ORDEN_COMPRA": pago.buy_order, "TBK_ID_SESION": "x"}
        )

        self.pedido.refresh_from_db()
        self.assertEqual(resultado.estado, Pago.Estado.EXPIRADO)
        self.assertEqual(self.pedido.estado, Pedido.Estado.CANCELADO)

    def test_token_desconocido_lanza_error(self):
        with self.assertRaises(ErrorPago):
            pagos.procesar_retorno({"token_ws": "no-existe"})

    def test_monto_distinto_no_aprueba_el_pago(self):
        pago, _ = self.iniciar()
        self.transaccion.commit.return_value = self.respuesta(
            pago,
            amount=1,
        )

        with self.assertRaises(ErrorPago):
            pagos.procesar_retorno({"token_ws": "token-123"})

        pago.refresh_from_db()
        self.pedido.refresh_from_db()
        self.assertEqual(pago.estado, Pago.Estado.INICIADO)
        self.assertEqual(self.pedido.estado, Pedido.Estado.PENDIENTE)

    def test_retorno_sin_parametros_lanza_error(self):
        with self.assertRaises(ErrorPago):
            pagos.procesar_retorno({})