from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.urls import reverse 

from .models import Categoria, Producto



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

