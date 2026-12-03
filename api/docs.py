"""Documentación OpenAPI (Swagger) de la API: respuestas, errores y ejemplos JSON.

Se mantiene separada de las vistas para que estas queden legibles. Cada
recurso documenta: resumen, parámetros de entrada, respuestas posibles con
ejemplos para los dos perfiles (Administrador y Usuario) y errores.
"""
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    PolymorphicProxySerializer,
    extend_schema,
    extend_schema_view,
)

from .serializers.atenciones import (
    AtencionAdminSerializer,
    AtencionEscrituraSerializer,
    AtencionSerializer,
    VecinoAdminSerializer,
    VecinoSerializer,
)
from .serializers.catalogos import (
    DelegacionAdminSerializer,
    DelegacionSerializer,
    TipoAtencionAdminSerializer,
    TipoAtencionSerializer,
)
from .serializers.comun import ErrorSerializer, MensajeSerializer

# ======================================================================
# Errores
# ======================================================================

def _error(codigo, error, mensaje, detalles=None):
    valor = {"estado": codigo, "error": error, "mensaje": mensaje}
    if detalles:
        valor["detalles"] = detalles
    return valor


ERRORES = {
    400: OpenApiResponse(
        ErrorSerializer, description="Datos inválidos: el detalle indica el error de cada campo.",
        examples=[OpenApiExample("Validación", response_only=True, value=_error(
            400, "solicitud_invalida",
            "Los datos enviados no son válidos. Revisa el detalle de cada campo.",
            {"codigo": ["Ya existe una delegación con este código."]},
        ))],
    ),
    401: OpenApiResponse(
        ErrorSerializer, description="Falta el token de acceso, no es válido o expiró.",
        examples=[OpenApiExample("Sin token", response_only=True, value=_error(
            401, "no_autenticado",
            "Debes autenticarte con un token de acceso válido: cabecera «Authorization: Bearer <token>». "
            "Obtén uno en /api/v1/auth/token/.",
        ))],
    ),
    403: OpenApiResponse(
        ErrorSerializer, description="El rol del usuario no tiene el permiso de esta operación.",
        examples=[OpenApiExample("Sin permiso", response_only=True, value=_error(
            403, "prohibido", "Tu perfil no tiene permiso para «Crear» en Delegaciones.",
        ))],
    ),
    404: OpenApiResponse(
        ErrorSerializer, description="El registro no existe o está fuera del alcance del usuario.",
        examples=[OpenApiExample("No encontrado", response_only=True, value=_error(
            404, "no_encontrado", "El recurso solicitado no existe o no está dentro de tu alcance.",
        ))],
    ),
    409: OpenApiResponse(
        ErrorSerializer, description="Una regla de negocio impide la operación.",
        examples=[OpenApiExample("Con datos asociados", response_only=True, value=_error(
            409, "conflicto",
            "No se puede eliminar la delegación Centro porque tiene 8 usuario(s) y 4 atención(es) "
            "asociados. Márcala como Inactiva desde Editar para conservar el historial.",
        ))],
    ),
    429: OpenApiResponse(
        ErrorSerializer, description="Demasiadas solicitudes o cuenta bloqueada por intentos fallidos.",
        examples=[OpenApiExample("Cuenta bloqueada", response_only=True, value=_error(
            429, "demasiadas_solicitudes",
            "Has superado el límite de intentos. Espera 10 minutos antes de volver a intentar.",
        ))],
    ),
}


def errores(*codigos):
    return {codigo: ERRORES[codigo] for codigo in codigos}


# ======================================================================
# Parámetros de los listados
# ======================================================================

def _param_busqueda(campos):
    return OpenApiParameter(
        "search", OpenApiTypes.STR, description=f"Búsqueda sin tildes ni mayúsculas en: {campos}.",
    )


def _param_orden(campos):
    return OpenApiParameter(
        "ordering", OpenApiTypes.STR,
        description=f"Orden por {campos}. Con «-» delante es descendente (por ejemplo «-codigo»).",
    )


ELIMINADO = OpenApiResponse(
    MensajeSerializer, description="Borrado lógico: el registro deja de aparecer pero se conserva en el historial.",
    examples=[OpenApiExample("Eliminado", response_only=True, value={
        "mensaje": "Delegación DEL08: registro eliminado (borrado lógico; se conserva en el historial).",
    })],
)

PERFILES = (
    "La respuesta depende del perfil: el **Administrador** recibe todos los campos y el perfil "
    "**Usuario** solo los públicos."
)

# ======================================================================
# Mantenedor 1: Delegaciones
# ======================================================================

DELEGACION_ADMIN = {
    "id": 8, "codigo": "DEL08", "nombre": "Delegación Prueba API", "comuna": "La Serena",
    "direccion": "Calle Prueba 123", "estado": "Activa", "descripcion": "Creada desde la API.",
    "color": "#2E7D32", "total_funcionarios": 0, "total_atenciones": 0,
    "creado": "2026-12-03T10:15:00-03:00", "modificado": "2026-12-03T10:15:00-03:00",
}
DELEGACION_USUARIO = {
    "id": 1, "codigo": "DEL01", "nombre": "Centro", "comuna": "La Serena",
    "direccion": "Arturo Prat 451", "estado": "Activa",
}
DELEGACION_RESPUESTA = PolymorphicProxySerializer(
    component_name="DelegacionRespuesta",
    serializers=[DelegacionAdminSerializer, DelegacionSerializer],
    resource_type_field_name=None,
)
_EJEMPLOS_DELEGACION = [
    OpenApiExample("Perfil Administrador", value=DELEGACION_ADMIN, response_only=True),
    OpenApiExample("Perfil Usuario", value=DELEGACION_USUARIO, response_only=True),
]
_CREAR_DELEGACION = OpenApiExample("Nueva delegación", request_only=True, value={
    "codigo": "DEL08", "nombre": "Delegación Prueba API", "comuna": "La Serena",
    "direccion": "Calle Prueba 123", "estado": "Activa", "color": "#2E7D32",
    "descripcion": "Creada desde la API.",
})

esquema_delegaciones = extend_schema_view(
    list=extend_schema(
        tags=["Delegaciones"], summary="Listar delegaciones",
        description="Lista paginada de delegaciones vigentes. Requiere el permiso «Ver» de Delegaciones. " + PERFILES,
        parameters=[
            _param_busqueda("código, nombre, comuna y dirección"),
            _param_orden("id, codigo, nombre, comuna y estado"),
            OpenApiParameter("estado", OpenApiTypes.STR, enum=["Activa", "Inactiva"], description="Filtra por estado."),
        ],
        responses={200: DELEGACION_RESPUESTA, **errores(400, 401, 403)},
        examples=_EJEMPLOS_DELEGACION,
    ),
    retrieve=extend_schema(
        tags=["Delegaciones"], summary="Consultar una delegación",
        description="Detalle de una delegación. " + PERFILES,
        responses={200: DELEGACION_RESPUESTA, **errores(401, 403, 404)}, examples=_EJEMPLOS_DELEGACION,
    ),
    create=extend_schema(
        tags=["Delegaciones"], summary="Crear una delegación",
        description=(
            "Requiere el permiso «Crear» de Delegaciones (Superadministrador). El código se guarda en "
            "mayúsculas y debe ser único, también frente a delegaciones eliminadas."
        ),
        request=DelegacionAdminSerializer,
        responses={201: DELEGACION_RESPUESTA, **errores(400, 401, 403)},
        examples=[_CREAR_DELEGACION, _EJEMPLOS_DELEGACION[0]],
    ),
    update=extend_schema(
        tags=["Delegaciones"], summary="Reemplazar una delegación (PUT)",
        description="Envía todos los campos. Requiere el permiso «Editar» de Delegaciones.",
        request=DelegacionAdminSerializer,
        responses={200: DELEGACION_RESPUESTA, **errores(400, 401, 403, 404)},
        examples=[_CREAR_DELEGACION, _EJEMPLOS_DELEGACION[0]],
    ),
    partial_update=extend_schema(
        tags=["Delegaciones"], summary="Modificar campos de una delegación (PATCH)",
        description="Envía solo los campos que cambian. Requiere el permiso «Editar» de Delegaciones.",
        request=DelegacionAdminSerializer,
        responses={200: DELEGACION_RESPUESTA, **errores(400, 401, 403, 404)},
        examples=[OpenApiExample("Inactivar", request_only=True, value={"estado": "Inactiva"}), _EJEMPLOS_DELEGACION[0]],
    ),
    destroy=extend_schema(
        tags=["Delegaciones"], summary="Eliminar una delegación",
        description=(
            "Borrado lógico. Requiere el permiso «Eliminar» de Delegaciones. Si la delegación tiene "
            "usuarios, atenciones o metas asociados responde 409 y sugiere marcarla Inactiva."
        ),
        responses={200: ELIMINADO, **errores(401, 403, 404, 409)},
    ),
)

# ======================================================================
# Mantenedor 2: Tipo de Atención
# ======================================================================

TIPO_ADMIN = {
    "id": 1, "codigo": "TAT01", "nombre": "Social", "descripcion": "Apoyo social a vecinos y familias.",
    "estado": "Activo",
    "sub_atenciones": [
        {"id": 1, "codigo": "SAT01", "nombre": "Ayuda social", "estado": "Activo"},
        {"id": 2, "codigo": "SAT02", "nombre": "Orientación social", "estado": "Activo"},
    ],
    "total_atenciones": 4, "creado": "2026-11-05T03:37:00-03:00", "modificado": "2026-11-05T03:37:00-03:00",
}
TIPO_USUARIO = {key: value for key, value in TIPO_ADMIN.items() if key not in ("total_atenciones", "creado", "modificado")}
TIPO_RESPUESTA = PolymorphicProxySerializer(
    component_name="TipoAtencionRespuesta",
    serializers=[TipoAtencionAdminSerializer, TipoAtencionSerializer],
    resource_type_field_name=None,
)
_EJEMPLOS_TIPO = [
    OpenApiExample("Perfil Administrador", value=TIPO_ADMIN, response_only=True),
    OpenApiExample("Perfil Usuario", value=TIPO_USUARIO, response_only=True),
]
_CREAR_TIPO = OpenApiExample("Nuevo tipo", request_only=True, value={
    "codigo": "TAT10", "nombre": "Medioambiente", "descripcion": "Denuncias y consultas ambientales.",
    "estado": "Activo",
})

esquema_tipos = extend_schema_view(
    list=extend_schema(
        tags=["Tipos de atención"], summary="Listar tipos de atención",
        description="Lista paginada con sus sub atenciones. Requiere el permiso «Ver» de Tipo de Atención. " + PERFILES,
        parameters=[
            _param_busqueda("código, nombre y descripción"),
            _param_orden("id, codigo, nombre y estado"),
            OpenApiParameter("estado", OpenApiTypes.STR, enum=["Activo", "Inactivo"], description="Filtra por estado."),
        ],
        responses={200: TIPO_RESPUESTA, **errores(400, 401, 403)}, examples=_EJEMPLOS_TIPO,
    ),
    retrieve=extend_schema(
        tags=["Tipos de atención"], summary="Consultar un tipo de atención",
        responses={200: TIPO_RESPUESTA, **errores(401, 403, 404)}, examples=_EJEMPLOS_TIPO,
    ),
    create=extend_schema(
        tags=["Tipos de atención"], summary="Crear un tipo de atención",
        description="Requiere el permiso «Crear» de Tipo de Atención (Superadministrador o Coordinador).",
        request=TipoAtencionSerializer,
        responses={201: TIPO_RESPUESTA, **errores(400, 401, 403)}, examples=[_CREAR_TIPO, *_EJEMPLOS_TIPO],
    ),
    update=extend_schema(
        tags=["Tipos de atención"], summary="Reemplazar un tipo de atención (PUT)",
        request=TipoAtencionSerializer,
        responses={200: TIPO_RESPUESTA, **errores(400, 401, 403, 404)}, examples=[_CREAR_TIPO, *_EJEMPLOS_TIPO],
    ),
    partial_update=extend_schema(
        tags=["Tipos de atención"], summary="Modificar campos de un tipo de atención (PATCH)",
        request=TipoAtencionSerializer,
        responses={200: TIPO_RESPUESTA, **errores(400, 401, 403, 404)},
        examples=[OpenApiExample("Inactivar", request_only=True, value={"estado": "Inactivo"}), *_EJEMPLOS_TIPO],
    ),
    destroy=extend_schema(
        tags=["Tipos de atención"], summary="Eliminar un tipo de atención",
        description=(
            "Borrado lógico. Requiere el permiso «Eliminar» (Superadministrador). Un tipo con sub "
            "atenciones o atenciones asociadas no se elimina: responde 409."
        ),
        responses={200: ELIMINADO, **errores(401, 403, 404, 409)},
    ),
)

# ======================================================================
# Transacción: Atenciones
# ======================================================================

ATENCION_USUARIO = {
    "id": 15, "numero": "ATN-0015", "fecha": "2026-12-03T10:15:00-03:00", "estado": "received",
    "estado_nombre": "Ingresada", "delegacion": {"id": 1, "codigo": "DEL01", "nombre": "Centro"},
    "tipo": {"id": 1, "codigo": "TAT01", "nombre": "Social"},
    "sub_atencion": {"id": 1, "codigo": "SAT01", "nombre": "Ayuda social"},
    "descripcion": "Vecina solicita ayuda social para su grupo familiar.",
    "vecino": {"id": 1, "nombre": "María González Rojas", "rut": "**.***.111-1"},
    "responsable": {"nombre": "Funcionario Centro"},
    "tiene_evidencia": False, "tiene_adjunto": False,
}
ATENCION_ADMIN = {
    **ATENCION_USUARIO,
    "vecino": {
        "id": 1, "rut": "11.111.111-1", "nombre": "María González Rojas", "telefono": "+56911111111",
        "correo": "maria.gonzalez@ejemplo.cl", "estado": "Activo",
    },
    "responsable": {"nombre": "Funcionario Centro", "id": 7, "usuario": "funcionario", "correo": "funcionario@example.test"},
    "evidencia": None, "adjunto": None, "modificado": "2026-12-03T10:15:00-03:00",
}
ATENCION_RESPUESTA = PolymorphicProxySerializer(
    component_name="AtencionRespuesta",
    serializers=[AtencionAdminSerializer, AtencionSerializer],
    resource_type_field_name=None,
)
_EJEMPLOS_ATENCION = [
    OpenApiExample("Perfil Administrador", value=ATENCION_ADMIN, response_only=True),
    OpenApiExample("Perfil Usuario (datos del vecino protegidos)", value=ATENCION_USUARIO, response_only=True),
]

esquema_atenciones = extend_schema_view(
    list=extend_schema(
        tags=["Atenciones"], summary="Listar atenciones",
        description=(
            "Atenciones dentro del alcance del rol: el Funcionario ve solo las que registró, el Delegado las "
            "de su delegación y el Coordinador las de sus delegaciones autorizadas. " + PERFILES
        ),
        parameters=[
            _param_busqueda("número, vecino, RUT, tipo, sub atención, responsable y delegación"),
            _param_orden("id, numero, fecha y estado"),
            OpenApiParameter("estado", OpenApiTypes.STR, enum=["received", "in_progress", "resolved"], description="Filtra por estado."),
            OpenApiParameter("delegacion", OpenApiTypes.INT, description="Id de la delegación."),
            OpenApiParameter("tipo", OpenApiTypes.INT, description="Id del tipo de atención."),
            OpenApiParameter("desde", OpenApiTypes.DATE, description="Registradas desde esta fecha (AAAA-MM-DD)."),
            OpenApiParameter("hasta", OpenApiTypes.DATE, description="Registradas hasta esta fecha (AAAA-MM-DD)."),
        ],
        responses={200: ATENCION_RESPUESTA, **errores(400, 401, 403)}, examples=_EJEMPLOS_ATENCION,
    ),
    retrieve=extend_schema(
        tags=["Atenciones"], summary="Consultar una atención",
        description="Una atención fuera del alcance del rol responde 404. " + PERFILES,
        responses={200: ATENCION_RESPUESTA, **errores(401, 403, 404)}, examples=_EJEMPLOS_ATENCION,
    ),
    create=extend_schema(
        tags=["Atenciones"], summary="Registrar una atención",
        description=(
            "Requiere el permiso «Crear» de Atenciones. El número (ATN-0000), la fecha, el responsable y el "
            "estado «Ingresada» se asignan solos. Delegado y Funcionario registran en su delegación; el "
            "Coordinador y el Administrador indican `delegacion`."
        ),
        request=AtencionEscrituraSerializer,
        responses={201: ATENCION_RESPUESTA, **errores(400, 401, 403)},
        examples=[
            OpenApiExample("Funcionario o Delegado", request_only=True, value={
                "vecino": 1, "tipo": 1, "sub_atencion": 1,
                "descripcion": "Vecina solicita ayuda social para su grupo familiar.",
            }),
            OpenApiExample("Coordinador o Administrador (elige la delegación)", request_only=True, value={
                "vecino": 1, "delegacion": 4, "tipo": 1, "sub_atencion": 1,
                "descripcion": "Vecino solicita orientación para postular a un beneficio.",
            }),
            *_EJEMPLOS_ATENCION,
        ],
    ),
    update=extend_schema(
        tags=["Atenciones"], summary="Modificar una atención (PUT)",
        description=(
            "Requiere el permiso «Editar» de Atenciones. Envía tipo, sub atención, descripción y estado. "
            "El vecino y la delegación no se cambian."
        ),
        request=AtencionEscrituraSerializer,
        responses={200: ATENCION_RESPUESTA, **errores(400, 401, 403, 404)},
        examples=[
            OpenApiExample("Pasar a «En gestión»", request_only=True, value={
                "tipo": 1, "sub_atencion": 1,
                "descripcion": "Vecina solicita ayuda social para su grupo familiar.", "estado": "in_progress",
            }),
            *_EJEMPLOS_ATENCION,
        ],
    ),
    partial_update=extend_schema(
        tags=["Atenciones"], summary="Modificar campos de una atención (PATCH)",
        request=AtencionEscrituraSerializer,
        responses={200: ATENCION_RESPUESTA, **errores(400, 401, 403, 404)},
        examples=[OpenApiExample("Resolver", request_only=True, value={"estado": "resolved"}), *_EJEMPLOS_ATENCION],
    ),
    destroy=extend_schema(
        tags=["Atenciones"], summary="Eliminar una atención",
        description="Borrado lógico. Requiere el permiso «Eliminar» de Atenciones (Superadministrador).",
        responses={200: ELIMINADO, **errores(401, 403, 404)},
    ),
)

# ======================================================================
# Vecinos (consulta)
# ======================================================================

VECINO_RESPUESTA = PolymorphicProxySerializer(
    component_name="VecinoRespuesta",
    serializers=[VecinoAdminSerializer, VecinoSerializer],
    resource_type_field_name=None,
)
_EJEMPLOS_VECINO = [
    OpenApiExample("Perfil Administrador", response_only=True, value={
        "id": 1, "rut": "11.111.111-1", "nombre": "María González Rojas", "telefono": "+56911111111",
        "correo": "maria.gonzalez@ejemplo.cl", "estado": "Activo",
    }),
    OpenApiExample("Perfil Usuario (RUT enmascarado)", response_only=True, value={
        "id": 1, "nombre": "María González Rojas", "rut": "**.***.111-1",
    }),
]

esquema_vecinos = extend_schema_view(
    list=extend_schema(
        tags=["Vecinos"], summary="Buscar vecinos",
        description=(
            "Busca vecinos para registrar una atención (se puede buscar por el RUT completo). Requiere el "
            "permiso «Ver» o «Crear» de Atenciones. El perfil Usuario recibe solo el nombre y el RUT enmascarado."
        ),
        parameters=[_param_busqueda("RUT y nombre"), _param_orden("id y nombre")],
        responses={200: VECINO_RESPUESTA, **errores(400, 401, 403)}, examples=_EJEMPLOS_VECINO,
    ),
    retrieve=extend_schema(
        tags=["Vecinos"], summary="Consultar un vecino",
        responses={200: VECINO_RESPUESTA, **errores(401, 403, 404)}, examples=_EJEMPLOS_VECINO,
    ),
)
