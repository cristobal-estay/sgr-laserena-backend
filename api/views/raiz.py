"""Raíz de la API y respuesta JSON para rutas inexistentes."""
from django.urls import reverse
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from ..exceptions import respuesta_json


@extend_schema(exclude=True)
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def raiz(request):
    """Punto de entrada público: enlaces a la documentación y a los recursos."""

    def url(nombre):
        return request.build_absolute_uri(reverse(nombre))

    return Response({
        "nombre": "API SGR · Municipalidad de La Serena",
        "version": "v1",
        "documentacion": {
            "swagger": url("api:docs"),
            "redoc": url("api:redoc"),
            "openapi": url("api:schema"),
        },
        "autenticacion": {
            "token": url("api:token"),
            "renovar": url("api:token-refresh"),
            "verificar": url("api:token-verify"),
            "cerrar_sesion": url("api:logout"),
            "perfil": url("api:perfil"),
        },
        "recursos": {
            "delegaciones": url("api:delegacion-list"),
            "tipos_atencion": url("api:tipo-atencion-list"),
            "atenciones": url("api:atencion-list"),
            "vecinos": url("api:vecino-list"),
        },
    })


def no_encontrado(request, ruta=""):
    """Cualquier ruta /api/... que no existe responde 404 en JSON (no HTML)."""
    return respuesta_json(404, f"No existe el endpoint /api/{ruta}. Revisa la documentación en /api/docs/.")
