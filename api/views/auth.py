"""Autenticación JWT de la API (SimpleJWT) y perfil del usuario autenticado.

Endpoints:

- ``POST /api/v1/auth/token/``: usuario (o correo) y contraseña -> access + refresh.
- ``POST /api/v1/auth/token/refresh/``: refresh -> nuevo access y nuevo refresh
  (rotación: el refresh usado queda en la lista negra).
- ``POST /api/v1/auth/token/verify/``: indica si un token es válido.
- ``POST /api/v1/auth/logout/``: revoca el refresh (lista negra).
- ``GET  /api/v1/auth/perfil/``: datos del usuario del token.

Seguridad: límite de solicitudes por minuto, bloqueo tras 5 intentos fallidos
(compartido con el login web), cuentas inactivas o sin rol no reciben token y
cada inicio de sesión queda en la auditoría.
"""
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import (
    TokenBlacklistView,
    TokenObtainPairView,
    TokenRefreshView,
    TokenVerifyView,
)

from portal.access import allowed_delegations, get_role, module_permissions
from sgr_core.roles import ACTION_KEYS, MODULE_KEYS

from ..access import PERFIL_ADMINISTRADOR, datos_rol, nombre_visible, perfil_de
from ..docs import errores
from ..exceptions import CuentaBloqueada
from ..seguridad import (
    LOGIN_MAX_ATTEMPTS,
    auditar,
    cuenta_inactiva_con_clave_correcta,
    esta_bloqueado,
    limpiar_intentos,
    registrar_fallo,
)
from ..serializers.auth import (
    PerfilSerializer,
    RefreshRespuestaSerializer,
    TokenRespuestaSerializer,
    TokenSerializer,
    VerificacionRespuestaSerializer,
)
from ..serializers.comun import MensajeSerializer

CUENTA_INACTIVA = "Tu cuenta está inactiva. Comunícate con el coordinador o el delegado de tu delegación."

_TOKEN_EJEMPLO = {
    "access": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ0b2tlbl90eXBlIjoiYWNjZXNzIiwidXNlcl9pZCI6IjEifQ.firma",
    "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ0b2tlbl90eXBlIjoicmVmcmVzaCIsInVzZXJfaWQiOiIxIn0.firma",
    "tipo": "Bearer",
    "expira_en": 900,
    "perfil": "administrador",
    "rol": {"codigo": "ROL01", "nombre": "Superadministrador"},
}


class _ThrottleAuth:
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "auth"


class TokenView(_ThrottleAuth, TokenObtainPairView):
    serializer_class = TokenSerializer

    @extend_schema(
        tags=["Autenticación"], summary="Obtener token (access y refresh)",
        description=(
            "Envía el usuario (o el correo) y la contraseña. Devuelve el **access token** (15 minutos) "
            "y el **refresh token** (24 horas). Copia el `access` y pégalo en **Authorize**. "
            "Tras 5 intentos fallidos la cuenta se bloquea 10 minutos (igual que en la web)."
        ),
        responses={
            200: OpenApiResponse(TokenRespuestaSerializer, examples=[
                OpenApiExample("Token emitido", value=_TOKEN_EJEMPLO, response_only=True),
            ]),
            401: OpenApiResponse(errores(401)[401].response, description="Usuario o contraseña incorrectos, o cuenta inactiva.",
                                 examples=[OpenApiExample("Credenciales incorrectas", response_only=True, value={
                                     "estado": 401, "error": "no_autenticado", "mensaje": "Usuario o contraseña incorrectos.",
                                 })]),
            **errores(400, 403, 429),
        },
        examples=[
            OpenApiExample("Administrador", request_only=True, value={"username": "superadmin", "password": "Demo2026!"}),
            OpenApiExample("Funcionario con correo", request_only=True,
                           value={"username": "funcionario@example.test", "password": "Demo2026!"}),
        ],
    )
    def post(self, request, *args, **kwargs):
        datos = request.data if isinstance(request.data, dict) else {}
        username = str(datos.get("username") or "").strip()
        password = str(datos.get("password") or "")
        if username and esta_bloqueado(request, username):
            auditar(request, "api_login_blocked", objeto=username, detalle="Token rechazado: cuenta bloqueada")
            raise CuentaBloqueada()

        serializer = self.get_serializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except exceptions.AuthenticationFailed:
            if cuenta_inactiva_con_clave_correcta(username, password):
                raise exceptions.AuthenticationFailed(CUENTA_INACTIVA)
            intentos = registrar_fallo(request, username)
            auditar(request, "api_login_failed", objeto=username,
                    detalle=f"Intento fallido {intentos} de {LOGIN_MAX_ATTEMPTS}")
            if intentos >= LOGIN_MAX_ATTEMPTS:
                raise CuentaBloqueada()
            raise

        limpiar_intentos(request, username)
        auditar(request, "api_login", user=serializer.user, objeto=serializer.user.username,
                detalle="Token JWT emitido")
        return Response(serializer.validated_data)


class RefreshView(_ThrottleAuth, TokenRefreshView):
    @extend_schema(
        tags=["Autenticación"], summary="Renovar el access token",
        description=(
            "Envía el `refresh` y recibe un nuevo `access` y un nuevo `refresh`. El refresh usado queda "
            "revocado (rotación con lista negra): si alguien lo reutiliza recibe 401."
        ),
        responses={200: RefreshRespuestaSerializer, **errores(400, 401, 429)},
        examples=[OpenApiExample("Renovar", request_only=True, value={"refresh": "<refresh token>"})],
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class VerifyView(_ThrottleAuth, TokenVerifyView):
    @extend_schema(
        tags=["Autenticación"], summary="Verificar un token",
        description="Indica si un token (access o refresh) es válido y no ha expirado.",
        responses={
            200: OpenApiResponse(VerificacionRespuestaSerializer, examples=[OpenApiExample(
                "Válido", response_only=True, value={"valido": True, "mensaje": "El token es válido y no ha expirado."},
            )]),
            **errores(400, 401),
        },
        examples=[OpenApiExample("Verificar", request_only=True, value={"token": "<access o refresh>"})],
    )
    def post(self, request, *args, **kwargs):
        super().post(request, *args, **kwargs)
        return Response({"valido": True, "mensaje": "El token es válido y no ha expirado."})


class LogoutView(_ThrottleAuth, TokenBlacklistView):
    @extend_schema(
        tags=["Autenticación"], summary="Cerrar sesión (revocar el refresh)",
        description="El refresh token queda en la lista negra y ya no sirve para renovar.",
        responses={
            200: OpenApiResponse(MensajeSerializer, examples=[OpenApiExample("Sesión cerrada", response_only=True, value={
                "mensaje": "Sesión cerrada: el token de renovación quedó revocado.",
            })]),
            **errores(400, 401),
        },
        examples=[OpenApiExample("Cerrar sesión", request_only=True, value={"refresh": "<refresh token>"})],
    )
    def post(self, request, *args, **kwargs):
        super().post(request, *args, **kwargs)
        return Response({"mensaje": "Sesión cerrada: el token de renovación quedó revocado."})


class PerfilView(APIView):
    """Datos del usuario autenticado, su perfil, permisos y delegaciones."""

    @extend_schema(
        tags=["Autenticación"], summary="Perfil del usuario autenticado",
        description="Rol, perfil, grupo de Django, permisos y delegaciones del usuario del token.",
        responses={200: PerfilSerializer, **errores(401, 403)},
    )
    def get(self, request):
        user = request.user
        role = get_role(user)
        perfil = perfil_de(user)
        rol = datos_rol(user)
        if role.is_virtual:
            permisos = sorted(f"{modulo}.{accion}" for modulo in MODULE_KEYS for accion in ACTION_KEYS)
        else:
            permisos = sorted(f"{modulo}.{accion}" for modulo, accion in module_permissions(user))
        datos = {
            "id": user.pk,
            "usuario": user.username,
            "nombre": nombre_visible(user),
            "perfil": perfil,
            "rol": {"codigo": rol["codigo"], "nombre": rol["nombre"], "alcance": rol["alcance"]},
            "grupo": rol["grupo"],
            "permisos": permisos,
            "delegaciones": [
                {"id": d.pk, "codigo": d.code, "nombre": d.name} for d in allowed_delegations(user)
            ],
        }
        if perfil == PERFIL_ADMINISTRADOR:
            datos["correo"] = user.email
        return Response(datos)
