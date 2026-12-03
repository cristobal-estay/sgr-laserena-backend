"""Mantenedores expuestos por la API: Delegaciones y Tipo de Atención."""
from django.db.models import Count, Prefetch, Q
from rest_framework import serializers

from portal.crud.attention_types import attention_type_delete_guard
from portal.crud.delegations import delegation_delete_guard
from sgr_core.models import (
    CATALOG_STATUS_CHOICES,
    DELEGATION_STATUS_CHOICES,
    AttentionSubtype,
    AttentionType,
    Delegation,
)

from ..access import ids_delegaciones_permitidas
from ..docs import esquema_delegaciones, esquema_tipos
from ..serializers.catalogos import (
    DelegacionAdminSerializer,
    DelegacionSerializer,
    TipoAtencionAdminSerializer,
    TipoAtencionSerializer,
)
from .base import ViewSetSGR


def _filtrar_estado(queryset, params, opciones):
    estado = (params.get("estado") or "").strip()
    if not estado:
        return queryset
    validos = [valor for valor, _ in opciones]
    if estado not in validos:
        raise serializers.ValidationError({"estado": [f"Estado no válido. Usa {' o '.join(validos)}."]})
    return queryset.filter(status=estado)


@esquema_delegaciones
class DelegacionViewSet(ViewSetSGR):
    """Mantenedor 1: delegaciones municipales (GET, POST, PUT, PATCH y DELETE)."""

    modulo = "delegations"
    etiqueta = "Delegación"
    queryset = Delegation.alive.all()
    serializer_admin = DelegacionAdminSerializer
    serializer_usuario = DelegacionSerializer
    campos_busqueda = ("code", "name", "commune", "address")
    campos_orden = {"id": "id", "codigo": "code", "nombre": "name", "comuna": "commune", "estado": "status"}
    orden_por_defecto = ("code",)
    regla_eliminacion = staticmethod(delegation_delete_guard)

    def get_queryset(self):
        queryset = Delegation.alive.all()
        if getattr(self, "swagger_fake_view", False):
            return queryset.none()
        if self.es_admin():
            return queryset.annotate(
                num_funcionarios=Count(
                    "employees", filter=Q(employees__deleted_at__isnull=True), distinct=True,
                ),
                num_atenciones=Count(
                    "attentions", filter=Q(attentions__deleted_at__isnull=True), distinct=True,
                ),
            )
        # Perfil Usuario con permiso de ver: solo sus delegaciones (mínimo privilegio).
        return queryset.filter(pk__in=ids_delegaciones_permitidas(self.request.user))

    def filtrar(self, queryset, params):
        return _filtrar_estado(queryset, params, DELEGATION_STATUS_CHOICES)


@esquema_tipos
class TipoAtencionViewSet(ViewSetSGR):
    """Mantenedor 2: tipos de atención con sus sub atenciones."""

    modulo = "attention_types"
    etiqueta = "Tipo de atención"
    queryset = AttentionType.alive.all()
    serializer_admin = TipoAtencionAdminSerializer
    serializer_usuario = TipoAtencionSerializer
    campos_busqueda = ("code", "name", "description")
    campos_orden = {"id": "id", "codigo": "code", "nombre": "name", "estado": "status"}
    orden_por_defecto = ("code",)
    regla_eliminacion = staticmethod(attention_type_delete_guard)

    def get_queryset(self):
        queryset = AttentionType.alive.prefetch_related(
            Prefetch("subtypes", queryset=AttentionSubtype.alive.order_by("code")),
        )
        if getattr(self, "swagger_fake_view", False):
            return queryset.none()
        if self.es_admin():
            queryset = queryset.annotate(
                num_atenciones=Count(
                    "attentions", filter=Q(attentions__deleted_at__isnull=True), distinct=True,
                ),
            )
        return queryset

    def filtrar(self, queryset, params):
        return _filtrar_estado(queryset, params, CATALOG_STATUS_CHOICES)
