"""Protección del endpoint de tokens (Evaluación 4).

- Bloqueo por intentos fallidos: **el mismo contador que el inicio de sesión
  web** (5 intentos, 10 minutos), así que alternar entre la web y la API no da
  más intentos.
- Auditoría de los inicios de sesión por la API (correctos y fallidos).
"""
from django.contrib.auth import get_user_model
from django.core.cache import cache

from portal.audit import _client_ip
from portal.models import AuditLog
from portal.views import LOGIN_LOCKOUT_WINDOW, LOGIN_MAX_ATTEMPTS

User = get_user_model()


def _clave(request, username):
    # Misma clave que PortalLoginView._cache_key: el contador es compartido.
    ip = request.META.get("REMOTE_ADDR", "unknown")
    return f"login_attempts:{ip}:{(username or '').lower()}"


def esta_bloqueado(request, username):
    return cache.get(_clave(request, username), 0) >= LOGIN_MAX_ATTEMPTS


def registrar_fallo(request, username):
    """Suma un intento fallido y devuelve el total acumulado."""
    clave = _clave(request, username)
    intentos = cache.get(clave, 0) + 1
    cache.set(clave, intentos, LOGIN_LOCKOUT_WINDOW)
    return intentos


def limpiar_intentos(request, username):
    cache.delete(_clave(request, username))


def buscar_usuario(username):
    """Usuario por nombre de usuario o correo (igual que el login web)."""
    username = (username or "").strip()
    if not username:
        return None
    campo = "email__iexact" if "@" in username else "username__iexact"
    return User.objects.filter(**{campo: username}).first()


def cuenta_inactiva_con_clave_correcta(username, password):
    """True si la cuenta existe, está inactiva y la contraseña es la correcta."""
    user = buscar_usuario(username)
    return bool(user is not None and not user.is_active and password and user.check_password(password))


def auditar(request, accion, user=None, objeto="", detalle=""):
    """Registro de auditoría con un usuario explícito (el token aún no autentica)."""
    try:
        AuditLog.objects.create(
            user=user, action=accion, module="api", object_repr=(objeto or "")[:200],
            detail=detalle, ip=_client_ip(request),
        )
    except Exception:  # la auditoría nunca debe romper el flujo
        pass


__all__ = [
    "LOGIN_MAX_ATTEMPTS", "auditar", "buscar_usuario", "cuenta_inactiva_con_clave_correcta",
    "esta_bloqueado", "limpiar_intentos", "registrar_fallo",
]
