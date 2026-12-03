"""Respuestas de error JSON uniformes para toda la API (Evaluación 4).

Todas las respuestas de error tienen la misma forma, para que otra aplicación
las pueda consumir sin adivinar:

.. code-block:: json

    {
        "estado": 400,
        "error": "solicitud_invalida",
        "mensaje": "Los datos enviados no son válidos. Revisa el detalle de cada campo.",
        "detalles": {"codigo": ["Ya existe una delegación con este código."]}
    }

Los errores no controlados se responden como 500 con un mensaje genérico: la
traza queda en el log del servidor y nunca se envía al cliente.
"""
import logging

from django.http import JsonResponse
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger("api")

#: Código corto de cada estado HTTP (campo ``error``).
TIPOS_DE_ERROR = {
    400: "solicitud_invalida",
    401: "no_autenticado",
    403: "prohibido",
    404: "no_encontrado",
    405: "metodo_no_permitido",
    406: "formato_no_aceptado",
    409: "conflicto",
    415: "tipo_de_contenido_no_soportado",
    429: "demasiadas_solicitudes",
    500: "error_interno",
}

MENSAJES = {
    400: "Los datos enviados no son válidos. Revisa el detalle de cada campo.",
    401: (
        "Debes autenticarte con un token de acceso válido: cabecera "
        "«Authorization: Bearer <token>». Obtén uno en /api/v1/auth/token/."
    ),
    403: "Tu perfil no tiene permiso para realizar esta operación.",
    404: "El recurso solicitado no existe o no está dentro de tu alcance.",
    406: "La API solo responde en formato JSON (Accept: application/json).",
    415: "El contenido debe enviarse en formato JSON (Content-Type: application/json).",
    429: "Demasiadas solicitudes. Intenta nuevamente en unos segundos.",
    500: (
        "Ocurrió un error interno en el servidor. El incidente quedó registrado; "
        "intenta nuevamente más tarde."
    ),
}

TOKEN_INVALIDO = (
    "El token no es válido o expiró. Obtén uno nuevo en /api/v1/auth/token/ "
    "o renuévalo en /api/v1/auth/token/refresh/."
)


class Conflicto(exceptions.APIException):
    """409: la operación choca con el estado actual del registro."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "La operación no se puede realizar por el estado actual del registro."
    default_code = "conflicto"


class CuentaBloqueada(exceptions.APIException):
    """429: demasiados intentos fallidos de inicio de sesión."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_detail = "Has superado el límite de intentos. Espera 10 minutos antes de volver a intentar."
    default_code = "cuenta_bloqueada"


def cuerpo_error(codigo, mensaje, detalles=None):
    """Diccionario estándar de un error."""
    cuerpo = {
        "estado": codigo,
        "error": TIPOS_DE_ERROR.get(codigo, "error"),
        "mensaje": mensaje,
    }
    if detalles:
        cuerpo["detalles"] = detalles
    return cuerpo


def _texto(valor):
    """Primer mensaje legible de un detalle de DRF (str, lista o dict)."""
    if isinstance(valor, (list, tuple)):
        return _texto(valor[0]) if valor else ""
    if isinstance(valor, dict):
        return _texto(next(iter(valor.values()))) if valor else ""
    return str(valor)


def _mensaje_y_detalles(exc, response, context):
    codigo = response.status_code
    datos = response.data
    if isinstance(exc, exceptions.ValidationError):
        detalles = datos if isinstance(datos, dict) else {"general": datos}
        return MENSAJES[400], detalles
    if isinstance(exc, exceptions.ParseError):
        return "El cuerpo de la solicitud no es un JSON válido.", {"general": [_texto(datos.get("detail", ""))]}
    if isinstance(exc, exceptions.NotAuthenticated):
        return MENSAJES[401], None
    if isinstance(exc, exceptions.AuthenticationFailed) and datos.get("code") == "token_not_valid":
        return TOKEN_INVALIDO, None
    if isinstance(exc, exceptions.NotFound):
        return MENSAJES[404], None
    if isinstance(exc, exceptions.MethodNotAllowed):
        request = context.get("request")
        metodo = getattr(request, "method", "") or ""
        return f"El método {metodo} no está permitido en este recurso.", None
    if isinstance(exc, exceptions.Throttled):
        espera = int(exc.wait) if exc.wait else None
        if espera:
            return f"Demasiadas solicitudes. Intenta nuevamente en {espera} segundos.", None
        return MENSAJES[429], None
    if isinstance(exc, exceptions.UnsupportedMediaType):
        return MENSAJES[415], None
    if isinstance(exc, exceptions.NotAcceptable):
        return MENSAJES[406], None
    detalle = datos.get("detail") if isinstance(datos, dict) else datos
    return (_texto(detalle) or MENSAJES.get(codigo, "Error.")), None


def manejar_excepcion(exc, context):
    """``EXCEPTION_HANDLER`` de DRF: toda respuesta de error en el formato estándar."""
    response = exception_handler(exc, context)
    if response is None:
        logger.exception("Error no controlado en la API", exc_info=exc)
        return Response(cuerpo_error(500, MENSAJES[500]), status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    mensaje, detalles = _mensaje_y_detalles(exc, response, context)
    response.data = cuerpo_error(response.status_code, mensaje, detalles)
    return response


def respuesta_json(codigo, mensaje=None):
    """Error JSON fuera de DRF (rutas inexistentes y vistas de error de Django)."""
    return JsonResponse(
        cuerpo_error(codigo, mensaje or MENSAJES.get(codigo, "Error.")),
        status=codigo,
        content_type="application/json; charset=utf-8",
        json_dumps_params={"ensure_ascii": False},
    )
