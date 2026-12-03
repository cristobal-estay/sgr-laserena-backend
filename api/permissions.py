"""Control de acceso basado en roles para la API (Evaluación 4).

``ModuloPermiso`` aplica a la API la misma matriz de permisos que la interfaz
web: el rol de cada usuario tiene un grupo de Django y cada casilla de la
matriz es un permiso (``sgr_core.<acción>_<módulo>``). Los verbos HTTP se
traducen a acciones de la matriz:

==========================  ==========
Operación                   Acción
==========================  ==========
GET (listar y consultar)    ``view``
POST                        ``create``
PUT / PATCH                 ``edit``
DELETE                      ``delete``
==========================  ==========

Sin permiso la API responde 403 y el intento queda en la auditoría. Esconder
un botón no basta: la decisión se toma siempre en el servidor.
"""
from rest_framework.permissions import BasePermission

from portal.access import get_role, has_permission
from portal.audit import audit
from sgr_core.roles import ACTIONS, MODULES

#: Acción de la matriz según la acción del ViewSet.
ACCIONES_POR_ACCION = {
    "list": "view",
    "retrieve": "view",
    "create": "create",
    "update": "edit",
    "partial_update": "edit",
    "destroy": "delete",
}

#: Acción de la matriz según el método HTTP (vistas que no son ViewSet).
ACCIONES_POR_METODO = {
    "GET": "view",
    "HEAD": "view",
    "OPTIONS": "view",
    "POST": "create",
    "PUT": "edit",
    "PATCH": "edit",
    "DELETE": "delete",
}

NOMBRE_MODULO = dict(MODULES)
NOMBRE_ACCION = dict(ACTIONS)


def acciones_requeridas(request, view):
    """Acciones de la matriz que habilitan la operación (basta una)."""
    especiales = getattr(view, "acciones_permitidas", {})
    accion = getattr(view, "action", None)
    if accion in especiales:
        return tuple(especiales[accion])
    if accion in ACCIONES_POR_ACCION:
        return (ACCIONES_POR_ACCION[accion],)
    return (ACCIONES_POR_METODO.get(request.method, "view"),)


class ModuloPermiso(BasePermission):
    """Exige un rol activo y el permiso de Django del módulo de la vista.

    La vista declara ``modulo`` (por ejemplo ``"attentions"``). Si no lo
    declara, basta con tener un rol activo (por ejemplo, ver el propio perfil).
    """

    message = "Tu perfil no tiene permiso para realizar esta operación."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False  # IsAuthenticated (primero en la lista) responde 401.
        if get_role(user) is None:
            self.message = "Tu cuenta no tiene un rol activo en el sistema."
            return False
        modulo = getattr(view, "modulo", None)
        if modulo is None:
            return True
        acciones = acciones_requeridas(request, view)
        if any(has_permission(user, modulo, accion) for accion in acciones):
            return True
        audit(
            request, "access_denied", module=modulo, object_repr=request.path,
            detail=f"API {request.method} {request.path} ({modulo}.{'/'.join(acciones)})",
        )
        self.message = (
            f"Tu perfil no tiene permiso para «{NOMBRE_ACCION.get(acciones[0], acciones[0])}» "
            f"en {NOMBRE_MODULO.get(modulo, modulo)}."
        )
        return False
