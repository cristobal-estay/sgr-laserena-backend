"""Perfiles de la API y alcance de datos (Evaluación 4).

La API reutiliza las reglas de autorización del portal (``portal.access``):

- El **rol** define qué puede hacer cada usuario: cada operación exige el
  permiso de Django del módulo (``sgr_core.<acción>_<módulo>``), igual que en
  la interfaz web (ver ``api.permissions.ModuloPermiso``).
- El **perfil** de la pauta define qué campos ve:

  * ``administrador``: rol con alcance "Todas las delegaciones"
    (Superadministrador). Ve todos los campos e información sensible.
  * ``usuario``: el resto de los roles (Coordinador, Delegado y Funcionario).
    Ve solo campos públicos e información operacional: nunca correos,
    teléfonos ni RUT completos.

- El **alcance de datos** limita los registros: un funcionario solo ve las
  atenciones que él registró; un delegado, las de su delegación; un
  coordinador, las de sus delegaciones autorizadas.
"""
from django.contrib.auth import get_user_model

from operaciones.models import Attention
from portal.access import allowed_delegations, get_role

User = get_user_model()

PERFIL_ADMINISTRADOR = "administrador"
PERFIL_USUARIO = "usuario"


def perfil_de(user):
    """Perfil de la pauta del usuario autenticado o ``None`` sin rol activo."""
    role = get_role(user)
    if role is None:
        return None
    return PERFIL_ADMINISTRADOR if role.scope == "all" else PERFIL_USUARIO


def es_administrador(user):
    return perfil_de(user) == PERFIL_ADMINISTRADOR


def datos_rol(user):
    """Código, nombre, alcance y grupo de Django del rol del usuario (o ``None``).

    El superusuario no tiene ficha de funcionario: se muestra con el rol de
    su grupo de Django (ROL01 · Superadministrador).
    """
    role = get_role(user)
    if role is None:
        return None
    if role.is_virtual:
        grupo = user.groups.filter(sgr_role__isnull=False).select_related("sgr_role").first()
        if grupo is not None:
            return {"codigo": grupo.sgr_role.code, "nombre": grupo.sgr_role.name,
                    "alcance": role.scope, "grupo": grupo.name}
        return {"codigo": "SUPERUSUARIO", "nombre": "Superusuario", "alcance": role.scope, "grupo": None}
    group = user.employee.role.group
    return {"codigo": role.code, "nombre": role.name, "alcance": role.scope,
            "grupo": group.name if group is not None else None}


def ids_delegaciones_permitidas(user):
    """Ids de las delegaciones activas que el usuario puede gestionar."""
    return [delegation.pk for delegation in allowed_delegations(user)]


def delegacion_fija(user):
    """Delegación base de los perfiles que no eligen delegación (o ``None``).

    Delegado y Funcionario registran siempre en su propia delegación; el
    Coordinador y el Superadministrador eligen entre las permitidas.
    """
    role = get_role(user)
    if role is None or role.scope not in ("own_delegation", "own_records"):
        return None
    employee = getattr(user, "employee", None)
    return employee.delegation if employee is not None else None


def atenciones_visibles(user):
    """Atenciones vivas dentro del alcance del rol del usuario."""
    queryset = Attention.alive.select_related(
        "neighbor", "delegation", "attention_type", "attention_subtype", "responsible",
    )
    role = get_role(user)
    if role is None:
        return queryset.none()
    if role.scope == "all":
        return queryset
    queryset = queryset.filter(delegation_id__in=ids_delegaciones_permitidas(user))
    if role.scope == "own_records":
        queryset = queryset.filter(responsible_id=user.pk)
    return queryset


def enmascarar_rut(valor):
    """RUT con solo los 3 últimos dígitos y el verificador visibles.

    ``11.111.111-1`` -> ``**.***.111-1``. Un identificador que no es RUT
    conserva solo sus 3 últimos caracteres.
    """
    valor = (valor or "").strip()
    if not valor:
        return ""
    if "-" not in valor:
        return "*" * max(len(valor) - 3, 0) + valor[-3:]
    cuerpo, verificador = valor.rsplit("-", 1)
    total = sum(caracter.isdigit() for caracter in cuerpo)
    vistos = 0
    resultado = []
    for caracter in cuerpo:
        if caracter.isdigit():
            vistos += 1
            resultado.append(caracter if vistos > total - 3 else "*")
        else:
            resultado.append(caracter)
    return f"{''.join(resultado)}-{verificador}"


def nombre_visible(user):
    """Nombre y apellido del usuario, o su nombre de usuario."""
    if user is None:
        return ""
    return user.get_full_name() or user.username
