import uuid

from django.conf import settings
from django.db import transaction

from transbank.common.integration_api_keys import IntegrationApiKeys
from transbank.common.integration_commerce_codes import (
    IntegrationCommerceCodes,
)
from transbank.common.integration_type import IntegrationType
from transbank.common.options import WebpayOptions
from transbank.webpay.webpay_plus.transaction import Transaction

from .models import Pago, Pedido


class ErrorPago(Exception):
    """Error que impide iniciar o confirmar un pago."""


def _transaccion():
    codigo = settings.WEBPAY_COMMERCE_CODE or IntegrationCommerceCodes.WEBPAY_PLUS
    clave = settings.WEBPAY_API_KEY or IntegrationApiKeys.WEBPAY

    return Transaction(WebpayOptions(codigo, clave, IntegrationType.TEST))


def iniciar_pago(pedido, return_url):
    total = pedido.total
    monto = int(total)

    if monto != total or monto < 1:
        raise ErrorPago("El monto del pedido no es válido para Webpay.")

    with transaction.atomic():
        pedido = Pedido.objects.select_for_update().get(pk=pedido.pk)

        if pedido.estado != Pedido.Estado.PENDIENTE:
            raise ErrorPago("El pedido no está pendiente de pago.")

        pedido.pagos.filter(estado=Pago.Estado.INICIADO).update(
            estado=Pago.Estado.EXPIRADO,
        )

        sufijo = uuid.uuid4().hex[:8]
        pago = Pago.objects.create(
            pedido=pedido,
            buy_order=f"P{pedido.pk}-{sufijo}",
            session_id=f"S{pedido.pk}-{sufijo}",
            monto=monto,
        )

    try:
        respuesta = _transaccion().create(
            pago.buy_order,
            pago.session_id,
            pago.monto,
            return_url,
        )
        token = respuesta["token"]
        url = respuesta["url"]
    except Exception as error:
        pago.estado = Pago.Estado.RECHAZADO
        pago.respuesta = {"error": str(error)}
        pago.save(update_fields=["estado", "respuesta", "actualizado"])
        raise ErrorPago("No pudimos iniciar el pago con Webpay.") from error

    pago.token = token
    pago.save(update_fields=["token", "actualizado"])

    return pago, url


def procesar_retorno(parametros):
    tbk_token = parametros.get("TBK_TOKEN")
    token_ws = parametros.get("token_ws")
    orden_compra = parametros.get("TBK_ORDEN_COMPRA")

    if tbk_token:
        pago = Pago.objects.filter(token=tbk_token).first()
        return _cerrar_sin_pago(pago, Pago.Estado.ABORTADO)

    if token_ws:
        return _confirmar(token_ws)

    if orden_compra:
        pago = Pago.objects.filter(buy_order=orden_compra).first()
        return _cerrar_sin_pago(pago, Pago.Estado.EXPIRADO)

    raise ErrorPago("El retorno de Webpay no es reconocido.")


def _cerrar_sin_pago(pago, estado):
    if pago is None:
        raise ErrorPago("No encontramos el pago asociado.")

    with transaction.atomic():
        pago = (
            Pago.objects
            .select_for_update()
            .select_related("pedido")
            .get(pk=pago.pk)
        )

        if pago.estado != Pago.Estado.INICIADO:
            return pago

        pago.estado = estado
        pago.save(update_fields=["estado", "actualizado"])

        if pago.pedido.estado == Pedido.Estado.PENDIENTE:
            pago.pedido.cancelar()

    return pago


def _confirmar(token):
    pago = Pago.objects.filter(token=token).first()

    if pago is None:
        raise ErrorPago("No encontramos el pago asociado.")

    with transaction.atomic():
        pago = (
            Pago.objects
            .select_for_update()
            .select_related("pedido")
            .get(pk=pago.pk)
        )

        if pago.estado != Pago.Estado.INICIADO:
            return pago

        try:
            respuesta = _transaccion().commit(token)
        except Exception as error:
            raise ErrorPago(
                "No pudimos confirmar el pago con Webpay."
            ) from error

        if (
            respuesta.get("buy_order") != pago.buy_order
            or respuesta.get("amount") != pago.monto
        ):
            raise ErrorPago("La respuesta de Webpay no coincide con el pago.")

        codigo = respuesta.get("response_code")
        aprobado = codigo == 0 and respuesta.get("status") == "AUTHORIZED"

        pago.codigo_respuesta = codigo
        pago.respuesta = respuesta

        if aprobado:
            pago.estado = Pago.Estado.APROBADO
            pago.codigo_autorizacion = respuesta.get("authorization_code", "")
            tarjeta = respuesta.get("card_detail") or {}
            pago.ultimos_digitos = str(tarjeta.get("card_number", ""))[-4:]
            pago.save()

            if pago.pedido.puede_pasar_a(Pedido.Estado.PAGADO):
                pago.pedido.cambiar_estado(Pedido.Estado.PAGADO)
        else:
            pago.estado = Pago.Estado.RECHAZADO
            pago.save()

            if pago.pedido.estado == Pedido.Estado.PENDIENTE:
                pago.pedido.cancelar()

    return pago