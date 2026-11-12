from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from catalogo.models import Categoria, Producto


class CarritoTests(TestCase):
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
            stock=5,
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
            username="cliente_prueba",
            email="cliente@example.com",
            password="ClaveSegura-2026!",
        )

    def setUp(self):
        self.url_detalle = reverse("carrito:detalle")
        self.url_agregar = reverse(
            "carrito:agregar",
            args=[self.producto.pk],
        )
        self.url_actualizar = reverse(
            "carrito:actualizar",
            args=[self.producto.pk],
        )
        self.url_eliminar = reverse(
            "carrito:eliminar",
            args=[self.producto.pk],
        )
        self.url_vaciar = reverse("carrito:vaciar")

    def agregar_producto(self, cantidad=1, producto=None):
        if producto is None:
            producto = self.producto

        return self.client.post(
            reverse("carrito:agregar", args=[producto.pk]),
            {"cantidad": cantidad},
        )

    def obtener_carrito(self):
        return self.client.session.get("carrito", {})

    def test_invitado_puede_ver_carrito_vacio(self):
        respuesta = self.client.get(self.url_detalle)

        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(
            respuesta,
            "carrito/detalle.html",
        )
        self.assertContains(
            respuesta,
            "Tu carrito está vacío.",
        )
        self.assertEqual(respuesta.context["items"], [])
        self.assertEqual(
            respuesta.context["total"],
            Decimal("0.00"),
        )
        self.assertEqual(
            respuesta.context["total_unidades"],
            0,
        )

    def test_invitado_puede_agregar_producto(self):
        respuesta = self.agregar_producto(cantidad=2)

        self.assertRedirects(
            respuesta,
            self.url_detalle,
        )
        self.assertEqual(
            self.obtener_carrito(),
            {str(self.producto.pk): 2},
        )

    def test_agregar_producto_repetido_suma_cantidades(self):
        self.agregar_producto(cantidad=1)
        self.agregar_producto(cantidad=2)

        self.assertEqual(
            self.obtener_carrito()[str(self.producto.pk)],
            3,
        )

    def test_agregar_rechaza_cantidades_invalidas(self):
        for cantidad in ["0", "-1", "1.5", "abc", ""]:
            with self.subTest(cantidad=cantidad):
                respuesta = self.agregar_producto(
                    cantidad=cantidad,
                )

                self.assertRedirects(
                    respuesta,
                    self.url_detalle,
                )
                self.assertEqual(
                    self.obtener_carrito(),
                    {},
                )

    def test_agregar_rechaza_cantidad_superior_al_stock(self):
        respuesta = self.agregar_producto(cantidad=6)

        self.assertRedirects(
            respuesta,
            self.url_detalle,
        )
        self.assertEqual(self.obtener_carrito(), {})

    def test_agregar_valida_stock_acumulado(self):
        self.agregar_producto(cantidad=4)

        respuesta = self.agregar_producto(cantidad=2)

        self.assertRedirects(
            respuesta,
            self.url_detalle,
        )
        self.assertEqual(
            self.obtener_carrito()[str(self.producto.pk)],
            4,
        )

    def test_producto_sin_stock_no_se_agrega(self):
        self.producto.stock = 0
        self.producto.save(update_fields=["stock"])

        self.agregar_producto()

        self.assertEqual(self.obtener_carrito(), {})

    def test_producto_inactivo_no_se_agrega(self):
        self.producto.activo = False
        self.producto.save(update_fields=["activo"])

        respuesta = self.agregar_producto()

        self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(self.obtener_carrito(), {})

    def test_producto_de_categoria_inactiva_no_se_agrega(self):
        self.categoria.activa = False
        self.categoria.save(update_fields=["activa"])

        respuesta = self.agregar_producto()

        self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(self.obtener_carrito(), {})

    def test_actualizar_reemplaza_cantidad(self):
        self.agregar_producto(cantidad=2)

        respuesta = self.client.post(
            self.url_actualizar,
            {"cantidad": 4},
        )

        self.assertRedirects(
            respuesta,
            self.url_detalle,
        )
        self.assertEqual(
            self.obtener_carrito()[str(self.producto.pk)],
            4,
        )

    def test_actualizar_rechaza_cantidades_invalidas(self):
        self.agregar_producto(cantidad=2)

        for cantidad in ["0", "-1", "1.5", "abc", "", "6"]:
            with self.subTest(cantidad=cantidad):
                respuesta = self.client.post(
                    self.url_actualizar,
                    {"cantidad": cantidad},
                )

                self.assertRedirects(
                    respuesta,
                    self.url_detalle,
                )
                self.assertEqual(
                    self.obtener_carrito()[str(self.producto.pk)],
                    2,
                )

    def test_actualizar_no_agrega_producto_ausente(self):
        respuesta = self.client.post(
            self.url_actualizar,
            {"cantidad": 2},
        )

        self.assertRedirects(
            respuesta,
            self.url_detalle,
        )
        self.assertEqual(self.obtener_carrito(), {})

    def test_calcula_subtotales_total_y_unidades(self):
        self.agregar_producto(cantidad=2)
        self.agregar_producto(
            cantidad=3,
            producto=self.otro_producto,
        )

        respuesta = self.client.get(self.url_detalle)

        items = {
            item["producto"].pk: item
            for item in respuesta.context["items"]
        }

        self.assertEqual(
            items[self.producto.pk]["subtotal"],
            Decimal("24000.00"),
        )
        self.assertEqual(
            items[self.otro_producto.pk]["subtotal"],
            Decimal("25500.00"),
        )
        self.assertEqual(
            respuesta.context["total"],
            Decimal("49500.00"),
        )
        self.assertEqual(
            respuesta.context["total_unidades"],
            5,
        )

    def test_total_utiliza_precio_actual_de_base_de_datos(self):
        self.agregar_producto(cantidad=2)

        self.producto.precio = Decimal("13000.00")
        self.producto.save(update_fields=["precio"])

        respuesta = self.client.get(self.url_detalle)

        self.assertEqual(
            respuesta.context["total"],
            Decimal("26000.00"),
        )
        self.assertEqual(
            self.obtener_carrito(),
            {str(self.producto.pk): 2},
        )

    def test_eliminar_conserva_los_otros_productos(self):
        self.agregar_producto(cantidad=2)
        self.agregar_producto(
            cantidad=1,
            producto=self.otro_producto,
        )

        respuesta = self.client.post(self.url_eliminar)

        self.assertRedirects(
            respuesta,
            self.url_detalle,
        )
        self.assertEqual(
            self.obtener_carrito(),
            {str(self.otro_producto.pk): 1},
        )

    def test_vaciar_elimina_todos_los_productos(self):
        self.agregar_producto(cantidad=2)
        self.agregar_producto(
            cantidad=1,
            producto=self.otro_producto,
        )

        respuesta = self.client.post(self.url_vaciar)

        self.assertRedirects(
            respuesta,
            self.url_detalle,
        )
        self.assertEqual(self.obtener_carrito(), {})

    def test_detalle_ajusta_cantidad_si_baja_stock(self):
        self.agregar_producto(cantidad=5)

        self.producto.stock = 2
        self.producto.save(update_fields=["stock"])

        respuesta = self.client.get(self.url_detalle)

        self.assertEqual(
            self.obtener_carrito()[str(self.producto.pk)],
            2,
        )
        self.assertEqual(
            respuesta.context["total_unidades"],
            2,
        )
        self.assertContains(
            respuesta,
            "Actualizamos tu carrito",
        )

    def test_detalle_retira_producto_que_quedo_sin_stock(self):
        self.agregar_producto(cantidad=2)

        self.producto.stock = 0
        self.producto.save(update_fields=["stock"])

        respuesta = self.client.get(self.url_detalle)

        self.assertEqual(self.obtener_carrito(), {})
        self.assertEqual(respuesta.context["items"], [])

    def test_detalle_retira_producto_inactivo(self):
        self.agregar_producto()

        self.producto.activo = False
        self.producto.save(update_fields=["activo"])

        respuesta = self.client.get(self.url_detalle)

        self.assertEqual(self.obtener_carrito(), {})
        self.assertEqual(respuesta.context["items"], [])

    def test_detalle_retira_productos_de_categoria_inactiva(self):
        self.agregar_producto()

        self.categoria.activa = False
        self.categoria.save(update_fields=["activa"])

        respuesta = self.client.get(self.url_detalle)

        self.assertEqual(self.obtener_carrito(), {})
        self.assertEqual(respuesta.context["items"], [])

    def test_iniciar_sesion_conserva_carrito_de_invitado(self):
        self.agregar_producto(cantidad=2)

        respuesta = self.client.post(
            reverse("cuentas:login"),
            {
                "username": "cliente_prueba",
                "password": "ClaveSegura-2026!",
            },
        )

        self.assertRedirects(
            respuesta,
            reverse("catalogo:catalogo"),
        )
        self.assertEqual(
            self.client.session["_auth_user_id"],
            str(self.usuario.pk),
        )
        self.assertEqual(
            self.obtener_carrito(),
            {str(self.producto.pk): 2},
        )

    def test_cliente_autenticado_puede_usar_carrito(self):
        self.client.force_login(self.usuario)

        respuesta = self.agregar_producto(cantidad=3)

        self.assertRedirects(
            respuesta,
            self.url_detalle,
        )
        self.assertEqual(
            self.obtener_carrito()[str(self.producto.pk)],
            3,
        )

    def test_operaciones_de_cambio_rechazan_get(self):
        self.agregar_producto(cantidad=2)
        carrito_original = self.obtener_carrito()

        for url in [
            self.url_agregar,
            self.url_actualizar,
            self.url_eliminar,
            self.url_vaciar,
        ]:
            with self.subTest(url=url):
                respuesta = self.client.get(url)

                self.assertEqual(
                    respuesta.status_code,
                    405,
                )
                self.assertEqual(
                    self.obtener_carrito(),
                    carrito_original,
                )

    def test_agregar_no_descuenta_stock(self):
        self.agregar_producto(cantidad=2)

        self.producto.refresh_from_db()

        self.assertEqual(self.producto.stock, 5)

    def test_post_sin_token_csrf_es_rechazado(self):
        cliente_con_csrf = Client(
            enforce_csrf_checks=True,
        )

        respuesta = cliente_con_csrf.post(
            self.url_agregar,
            {"cantidad": 1},
        )

        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(
            cliente_con_csrf.session.get("carrito", {}),
            {},
        )