"""Serializers de autenticación JWT (SimpleJWT) y del perfil del usuario."""
from django.contrib.auth import get_user_model
from rest_framework import exceptions, serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.settings import api_settings as jwt_settings

from ..access import datos_rol, perfil_de

User = get_user_model()


class TokenSerializer(TokenObtainPairSerializer):
    """Entrega el par de tokens (access + refresh) de un usuario con rol activo.

    El payload del token solo lleva datos no sensibles: el id del usuario, su
    perfil y el código del rol (nunca correo, RUT ni permisos detallados).
    """

    default_error_messages = {
        "no_active_account": "Usuario o contraseña incorrectos.",
    }

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        rol = datos_rol(user)
        token["perfil"] = perfil_de(user)
        token["rol"] = rol["codigo"] if rol is not None else None
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        rol = datos_rol(self.user)
        if rol is None:
            raise exceptions.PermissionDenied(
                "Tu cuenta no tiene un rol activo en el sistema; no se puede emitir un token."
            )
        data["tipo"] = "Bearer"
        data["expira_en"] = int(jwt_settings.ACCESS_TOKEN_LIFETIME.total_seconds())
        data["perfil"] = perfil_de(self.user)
        data["rol"] = {"codigo": rol["codigo"], "nombre": rol["nombre"]}
        return data


# ----------------------------------------------------------------------
# Esquemas de respuesta (documentación OpenAPI)
# ----------------------------------------------------------------------

class RolResumenSerializer(serializers.Serializer):
    codigo = serializers.CharField()
    nombre = serializers.CharField()


class TokenRespuestaSerializer(serializers.Serializer):
    access = serializers.CharField(help_text="Token de acceso (Bearer). Dura 15 minutos.")
    refresh = serializers.CharField(help_text="Token de renovación. Dura 24 horas y se rota al usarlo.")
    tipo = serializers.CharField(help_text="Siempre «Bearer».")
    expira_en = serializers.IntegerField(help_text="Segundos de vigencia del access token.")
    perfil = serializers.ChoiceField(choices=["administrador", "usuario"])
    rol = RolResumenSerializer()


class RefreshRespuestaSerializer(serializers.Serializer):
    access = serializers.CharField(help_text="Nuevo token de acceso.")
    refresh = serializers.CharField(help_text="Nuevo token de renovación (el anterior queda revocado).")


class VerificacionRespuestaSerializer(serializers.Serializer):
    valido = serializers.BooleanField()
    mensaje = serializers.CharField()


class PerfilRolSerializer(RolResumenSerializer):
    alcance = serializers.CharField(help_text="all, authorized, own_delegation u own_records.")


class PerfilDelegacionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    codigo = serializers.CharField()
    nombre = serializers.CharField()


class PerfilSerializer(serializers.Serializer):
    """Datos del usuario autenticado (el correo solo para el perfil Administrador)."""

    id = serializers.IntegerField()
    usuario = serializers.CharField()
    nombre = serializers.CharField()
    correo = serializers.CharField(required=False, help_text="Solo para el perfil Administrador.")
    perfil = serializers.ChoiceField(choices=["administrador", "usuario"])
    rol = PerfilRolSerializer()
    grupo = serializers.CharField(allow_null=True, help_text="Grupo de Django del rol.")
    permisos = serializers.ListField(child=serializers.CharField(), help_text="Permisos «módulo.acción».")
    delegaciones = PerfilDelegacionSerializer(many=True, help_text="Delegaciones que puede gestionar.")
