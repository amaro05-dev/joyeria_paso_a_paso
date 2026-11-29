from decimal import Decimal
from uuid import UUID
from unittest.mock import patch


from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from catalogo.models import (
    Categoria,
    DetallePedido,
    Pago,
    Pedido,
    Producto,
)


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


class CheckoutViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.categoria = Categoria.objects.create(
            nombre="Anillos checkout vista",
            activa=True,
        )

        cls.producto = Producto.objects.create(
            categoria=cls.categoria,
            nombre="Anillo de plata",
            precio=Decimal("12000.00"),
            stock=10,
            activo=True,
        )

        cls.usuario = get_user_model().objects.create_user(
            username="cliente_vista",
            email="cliente@example.com",
            password="ClaveSegura-2026!",
        )

        cls.otro_usuario = get_user_model().objects.create_user(
            username="otro_cliente",
            email="otro@example.com",
            password="ClaveSegura-2026!",
        )

    def setUp(self):
        self.url_checkout = reverse("carrito:checkout")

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

    def poner_carrito(self, cantidad=2):
        sesion = self.client.session
        sesion["carrito"] = {str(self.producto.pk): cantidad}
        sesion.save()

    def crear_pedido_directo(self, **cambios):
        datos = {
            "nombre_comprador": "Otra persona",
            "email": "otra@example.com",
            "telefono": "+56900000000",
            "empresa_envio": Pedido.EmpresaEnvio.STARKEN,
            "region": "Región Metropolitana",
            "comuna": "Santiago",
            "sucursal_envio": "Sucursal",
        }
        datos.update(cambios)
        return Pedido.objects.create(**datos)

    def test_checkout_con_carrito_vacio_redirige_al_carrito(self):
        respuesta = self.client.get(self.url_checkout)

        self.assertRedirects(respuesta, reverse("carrito:detalle"))

    def test_get_muestra_formulario_y_conserva_clave(self):
        self.poner_carrito()

        respuesta = self.client.get(self.url_checkout)

        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, "carrito/checkout.html")

        clave = self.client.session["checkout_clave"]
        UUID(clave)

        self.client.get(self.url_checkout)

        self.assertEqual(self.client.session["checkout_clave"], clave)

    def test_invitado_confirma_pedido(self):
        self.poner_carrito(2)
        self.client.get(self.url_checkout)

        respuesta = self.client.post(self.url_checkout, self.datos)

        pedido = Pedido.objects.get()

        self.assertRedirects(
            respuesta,
            reverse("carrito:pedido_recibido", args=[pedido.pk]),
        )

        self.producto.refresh_from_db()

        self.assertIsNone(pedido.usuario_id)
        self.assertEqual(self.producto.stock, 8)
        self.assertEqual(self.client.session.get("carrito"), {})
        self.assertIn(pedido.pk, self.client.session["pedidos_propios"])
        self.assertNotIn("checkout_clave", self.client.session)

    def test_datos_invalidos_no_crean_pedido(self):
        self.poner_carrito(2)

        datos = {**self.datos, "email": "correo-invalido"}

        respuesta = self.client.post(self.url_checkout, datos)

        self.producto.refresh_from_db()

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("email", respuesta.context["formulario"].errors)
        self.assertEqual(Pedido.objects.count(), 0)
        self.assertEqual(self.producto.stock, 10)
        self.assertEqual(
            self.client.session["carrito"],
            {str(self.producto.pk): 2},
        )

    def test_usuario_autenticado_queda_asociado(self):
        self.client.force_login(self.usuario)
        self.poner_carrito(1)

        self.client.post(self.url_checkout, self.datos)

        pedido = Pedido.objects.get()

        self.assertEqual(pedido.usuario_id, self.usuario.pk)

    def test_ignora_campos_manipulados(self):
        self.poner_carrito(1)
        self.client.get(self.url_checkout)
        clave = self.client.session["checkout_clave"]

        datos = {
            **self.datos,
            "usuario": self.otro_usuario.pk,
            "estado": Pedido.Estado.ENVIADO,
            "precio_unitario": "1.00",
            "clave_checkout": "00000000-0000-0000-0000-000000000000",
        }

        self.client.post(self.url_checkout, datos)

        pedido = Pedido.objects.get()
        detalle = pedido.detalles.get()

        self.assertIsNone(pedido.usuario_id)
        self.assertEqual(pedido.estado, Pedido.Estado.PENDIENTE)
        self.assertEqual(str(pedido.clave_checkout), clave)
        self.assertEqual(detalle.precio_unitario, Decimal("12000.00"))

    def test_reenvio_con_misma_clave_no_duplica_pedido(self):
        self.poner_carrito(2)
        self.client.get(self.url_checkout)
        clave = self.client.session["checkout_clave"]

        self.client.post(self.url_checkout, self.datos)
        pedido = Pedido.objects.get()

        sesion = self.client.session
        sesion["checkout_clave"] = clave
        sesion["carrito"] = {str(self.producto.pk): 2}
        sesion.save()

        respuesta = self.client.post(self.url_checkout, self.datos)

        self.producto.refresh_from_db()

        self.assertRedirects(
            respuesta,
            reverse("carrito:pedido_recibido", args=[pedido.pk]),
        )
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(self.producto.stock, 8)

    def test_cambio_de_stock_antes_de_confirmar_no_crea_pedido(self):
        self.poner_carrito(3)
        self.client.get(self.url_checkout)

        self.producto.stock = 1
        self.producto.save(update_fields=["stock"])

        respuesta = self.client.post(self.url_checkout, self.datos)

        self.assertRedirects(respuesta, reverse("carrito:detalle"))
        self.assertEqual(Pedido.objects.count(), 0)

    def test_pedido_recibido_para_invitado_propietario(self):
        self.poner_carrito(2)
        self.client.post(self.url_checkout, self.datos)
        pedido = Pedido.objects.get()

        respuesta = self.client.get(
            reverse("carrito:pedido_recibido", args=[pedido.pk])
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, f"#{pedido.pk}")
        self.assertEqual(respuesta.context["total"], Decimal("24000.00"))

    def test_pedido_recibido_rechaza_otro_cliente(self):
        pedido = self.crear_pedido_directo()

        respuesta = Client().get(
            reverse("carrito:pedido_recibido", args=[pedido.pk])
        )

        self.assertEqual(respuesta.status_code, 404)

    def test_pedido_recibido_para_usuario_dueno(self):
        pedido = self.crear_pedido_directo(usuario=self.usuario)
        self.client.force_login(self.usuario)

        respuesta = self.client.get(
            reverse("carrito:pedido_recibido", args=[pedido.pk])
        )

        self.assertEqual(respuesta.status_code, 200)

    def test_pedido_recibido_rechaza_otro_usuario(self):
        pedido = self.crear_pedido_directo(usuario=self.usuario)
        self.client.force_login(self.otro_usuario)

        respuesta = self.client.get(
            reverse("carrito:pedido_recibido", args=[pedido.pk])
        )

        self.assertEqual(respuesta.status_code, 404)

    def test_confirmacion_sin_token_csrf_es_rechazada(self):
        cliente = Client(enforce_csrf_checks=True)

        respuesta = cliente.post(self.url_checkout, self.datos)

        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(Pedido.objects.count(), 0)

class PagoVistasTests(TestCase):
    def setUp(self):
        categoria = Categoria.objects.create(nombre="Anillos vistas", activa=True)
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

        sesion = self.client.session
        sesion["pedidos_propios"] = [self.pedido.pk]
        sesion.save()

        parche = patch("catalogo.pagos._transaccion")
        self.transaccion = parche.start().return_value
        self.addCleanup(parche.stop)

        self.transaccion.create.return_value = {
            "token": "token-123",
            "url": "https://webpay.example/form",
        }

    def iniciar(self):
        self.client.post(
            reverse("carrito:iniciar_pago", args=[self.pedido.pk])
        )
        return Pago.objects.get(pedido=self.pedido)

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

    def url_resultado(self, pago):
        return reverse("carrito:resultado_pago", args=[pago.buy_order])

    def test_pago_pendiente_muestra_el_pedido_propio(self):
        respuesta = self.client.get(
            reverse("carrito:pago_pendiente", args=[self.pedido.pk])
        )

        self.assertContains(respuesta, "Pagar con Webpay")

    def test_pago_pendiente_ajeno_devuelve_404(self):
        cliente_ajeno = Client()

        respuesta = cliente_ajeno.get(
            reverse("carrito:pago_pendiente", args=[self.pedido.pk])
        )

        self.assertEqual(respuesta.status_code, 404)

    def test_iniciar_pago_envia_token_ws_a_webpay(self):
        respuesta = self.client.post(
            reverse("carrito:iniciar_pago", args=[self.pedido.pk])
        )

        self.assertContains(respuesta, 'name="token_ws"')
        self.assertContains(respuesta, "token-123")
        self.assertContains(respuesta, "https://webpay.example/form")

    def test_iniciar_pago_rechaza_get(self):
        respuesta = self.client.get(
            reverse("carrito:iniciar_pago", args=[self.pedido.pk])
        )

        self.assertEqual(respuesta.status_code, 405)

    def test_retorno_aprobado_marca_pedido_pagado(self):
        pago = self.iniciar()
        self.transaccion.commit.return_value = self.respuesta(pago)

        respuesta = self.client.get(
            reverse("carrito:retorno_webpay"),
            {"token_ws": "token-123"},
        )

        self.assertRedirects(
            respuesta,
            self.url_resultado(pago),
            fetch_redirect_response=False,
        )
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.PAGADO)

    def test_retorno_por_post_funciona_sin_sesion_ni_csrf(self):
        pago = self.iniciar()
        self.transaccion.commit.return_value = self.respuesta(pago)
        cliente_webpay = Client(enforce_csrf_checks=True)

        respuesta = cliente_webpay.post(
            reverse("carrito:retorno_webpay"),
            {"token_ws": "token-123"},
        )

        self.assertEqual(respuesta.status_code, 302)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.PAGADO)

    def test_resultado_aprobado_lleva_a_pedido_recibido(self):
        pago = self.iniciar()
        self.transaccion.commit.return_value = self.respuesta(pago)
        self.client.get(
            reverse("carrito:retorno_webpay"),
            {"token_ws": "token-123"},
        )

        respuesta = self.client.get(self.url_resultado(pago))

        self.assertRedirects(
            respuesta,
            reverse("carrito:pedido_recibido", args=[self.pedido.pk]),
            fetch_redirect_response=False,
        )

    def test_pago_rechazado_cancela_y_restaura_carrito(self):
        pago = self.iniciar()
        self.transaccion.commit.return_value = self.respuesta(
            pago,
            status="FAILED",
            response_code=-1,
        )
        self.client.get(
            reverse("carrito:retorno_webpay"),
            {"token_ws": "token-123"},
        )

        respuesta = self.client.get(self.url_resultado(pago))

        self.assertContains(respuesta, "Tu pago fue rechazado")
        self.pedido.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.CANCELADO)
        self.assertEqual(self.producto.stock, 10)
        self.assertEqual(
            self.client.session["carrito"],
            {str(self.producto.pk): 2},
        )

    def test_resultado_de_pedido_ajeno_devuelve_404(self):
        pago = self.iniciar()

        respuesta = Client().get(self.url_resultado(pago))

        self.assertEqual(respuesta.status_code, 404)

    def test_retorno_sin_parametros_lleva_a_pago_error(self):
        respuesta = self.client.get(reverse("carrito:retorno_webpay"))

        self.assertRedirects(
            respuesta,
            reverse("carrito:pago_error"),
            fetch_redirect_response=False,
        )

    def test_cancelar_pendiente_devuelve_stock_y_restaura_carrito(self):
        respuesta = self.client.post(
            reverse("carrito:cancelar_pendiente", args=[self.pedido.pk])
        )

        self.assertRedirects(
            respuesta,
            reverse("carrito:detalle"),
            fetch_redirect_response=False,
        )
        self.pedido.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.CANCELADO)
        self.assertEqual(self.producto.stock, 10)
        self.assertEqual(
            self.client.session["carrito"],
            {str(self.producto.pk): 2},
        )

    def test_no_cancela_si_hay_pago_en_curso(self):
        self.iniciar()

        self.client.post(
            reverse("carrito:cancelar_pendiente", args=[self.pedido.pk])
        )

        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.Estado.PENDIENTE)

    def test_pedido_recibido_pendiente_redirige_al_pago(self):
        respuesta = self.client.get(
            reverse("carrito:pedido_recibido", args=[self.pedido.pk])
        )

        self.assertRedirects(
            respuesta,
            reverse("carrito:pago_pendiente", args=[self.pedido.pk]),
            fetch_redirect_response=False,
        )