from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalogo.models import Categoria, DetallePedido, Pedido, Producto

class MisPedidosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.categoria = Categoria.objects.create(
            nombre="Anillos mis pedidos",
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
            username="cliente_pedidos_vista",
            email="cliente@example.com",
            password="ClaveSegura-2026!",
        )

        cls.otro_usuario = get_user_model().objects.create_user(
            username="otro_cliente_pedidos",
            email="otro@example.com",
            password="ClaveSegura-2026!",
        )

    def setUp(self):
        self.url_lista = reverse("cuentas:mis_pedidos")

    def crear_pedido(self, usuario=None, **cambios):
        datos = {
            "usuario": usuario,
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

    def crear_detalle(self, pedido, cantidad=2):
        return DetallePedido.objects.create(
            pedido=pedido,
            producto=self.producto,
            nombre_producto=self.producto.nombre,
            precio_unitario=self.producto.precio,
            cantidad=cantidad,
        )

    def test_lista_exige_iniciar_sesion(self):
        respuesta = self.client.get(self.url_lista)

        self.assertRedirects(
            respuesta,
            f"{reverse('cuentas:login')}?next={self.url_lista}",
            fetch_redirect_response=False,
        )

    def test_lista_muestra_solo_pedidos_propios(self):
        propio = self.crear_pedido(usuario=self.usuario)
        self.crear_pedido(usuario=self.otro_usuario)
        self.crear_pedido(usuario=None)

        self.client.force_login(self.usuario)
        respuesta = self.client.get(self.url_lista)

        pedidos = list(respuesta.context["pagina"].object_list)

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(pedidos, [propio])

    def test_lista_vacia_muestra_mensaje(self):
        self.client.force_login(self.usuario)

        respuesta = self.client.get(self.url_lista)

        self.assertContains(respuesta, "Todavía no tienes pedidos")

    def test_lista_ordena_del_mas_reciente_al_mas_antiguo(self):
        primero = self.crear_pedido(usuario=self.usuario)
        segundo = self.crear_pedido(usuario=self.usuario)

        self.client.force_login(self.usuario)
        respuesta = self.client.get(self.url_lista)

        pedidos = list(respuesta.context["pagina"].object_list)

        self.assertEqual(pedidos, [segundo, primero])

    def test_lista_pagina_de_a_diez_pedidos(self):
        for _ in range(11):
            self.crear_pedido(usuario=self.usuario)

        self.client.force_login(self.usuario)

        pagina_1 = self.client.get(self.url_lista)
        pagina_2 = self.client.get(self.url_lista, {"page": 2})

        self.assertEqual(len(pagina_1.context["pagina"]), 10)
        self.assertEqual(len(pagina_2.context["pagina"]), 1)

    def test_lista_rechaza_post(self):
        self.client.force_login(self.usuario)

        respuesta = self.client.post(self.url_lista)

        self.assertEqual(respuesta.status_code, 405)

    def test_detalle_propio_muestra_productos_y_total(self):
        pedido = self.crear_pedido(usuario=self.usuario)
        self.crear_detalle(pedido, cantidad=2)

        self.client.force_login(self.usuario)
        respuesta = self.client.get(
            reverse("cuentas:detalle_pedido", args=[pedido.pk])
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Anillo de plata")
        self.assertEqual(respuesta.context["total"], Decimal("24000.00"))

    def test_detalle_conserva_precio_historico(self):
        pedido = self.crear_pedido(usuario=self.usuario)
        self.crear_detalle(pedido, cantidad=2)

        self.producto.precio = Decimal("30000.00")
        self.producto.save(update_fields=["precio"])

        self.client.force_login(self.usuario)
        respuesta = self.client.get(
            reverse("cuentas:detalle_pedido", args=[pedido.pk])
        )

        self.assertEqual(respuesta.context["total"], Decimal("24000.00"))

    def test_detalle_ajeno_devuelve_404(self):
        pedido = self.crear_pedido(usuario=self.otro_usuario)

        self.client.force_login(self.usuario)
        respuesta = self.client.get(
            reverse("cuentas:detalle_pedido", args=[pedido.pk])
        )

        self.assertEqual(respuesta.status_code, 404)

    def test_pedido_de_invitado_no_se_vincula_por_correo(self):
        pedido = self.crear_pedido(
            usuario=None,
            email=self.usuario.email,
        )

        self.client.force_login(self.usuario)

        lista = self.client.get(self.url_lista)
        detalle = self.client.get(
            reverse("cuentas:detalle_pedido", args=[pedido.pk])
        )

        self.assertEqual(list(lista.context["pagina"].object_list), [])
        self.assertEqual(detalle.status_code, 404)

    def test_detalle_exige_iniciar_sesion(self):
        pedido = self.crear_pedido(usuario=self.usuario)
        url = reverse("cuentas:detalle_pedido", args=[pedido.pk])

        respuesta = self.client.get(url)

        self.assertRedirects(
            respuesta,
            f"{reverse('cuentas:login')}?next={url}",
            fetch_redirect_response=False,
        )