"""Transacción de negocio expuesta por la API: Atenciones (y consulta de Vecinos)."""
from datetime import date, datetime, time, timedelta

from django.urls import reverse
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.response import Response

from operaciones.models import Attention, Neighbor
from portal.access import allowed_delegations
from portal.crud.attentions import ATTENTIONS_MODULE
from sgr_core.models import AttentionSubtype, AttentionType

from ..access import atenciones_visibles, delegacion_fija
from ..docs import errores, esquema_atenciones, esquema_vecinos
from ..serializers.atenciones import (
    AtencionAdminSerializer,
    AtencionEscrituraSerializer,
    AtencionSerializer,
    VecinoAdminSerializer,
    VecinoSerializer,
)
from ..serializers.comun import DelegacionResumenSerializer, SubAtencionResumenSerializer
from .base import ViewSetSGR

ESTADOS = dict(Attention.AttentionStatus.choices)


def _inicio_del_dia(fecha):
    return timezone.make_aware(datetime.combine(fecha, time.min))


@esquema_atenciones
class AtencionViewSet(ViewSetSGR):
    """Transacción: atenciones ciudadanas (consultar, registrar, modificar y eliminar).

    Relaciona los mantenedores Delegación y Tipo/Sub atención con el Vecino y
    el Funcionario responsable. Aplica las mismas reglas que la interfaz web.
    """

    modulo = "attentions"
    etiqueta = "Atención"
    queryset = Attention.alive.all()
    serializer_admin = AtencionAdminSerializer
    serializer_usuario = AtencionSerializer
    campos_busqueda = ATTENTIONS_MODULE.search_fields
    campos_orden = {"id": "id", "numero": "id", "fecha": "created_at", "estado": "status"}
    orden_por_defecto = ("-id",)
    acciones_permitidas = {"opciones": ("view", "create", "edit")}

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Attention.objects.none()
        return atenciones_visibles(self.request.user)

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return AtencionEscrituraSerializer
        return self.serializer_lectura()

    def filtrar(self, queryset, params):
        errores_filtro = {}
        estado = (params.get("estado") or "").strip()
        if estado:
            if estado not in ESTADOS:
                errores_filtro["estado"] = ["Estado no válido. Usa received, in_progress o resolved."]
            else:
                queryset = queryset.filter(status=estado)
        for nombre, campo in (("delegacion", "delegation_id"), ("tipo", "attention_type_id")):
            valor = (params.get(nombre) or "").strip()
            if valor:
                if not valor.isdigit():
                    errores_filtro[nombre] = ["Debe ser un id numérico."]
                else:
                    queryset = queryset.filter(**{campo: int(valor)})
        for nombre in ("desde", "hasta"):
            valor = (params.get(nombre) or "").strip()
            if not valor:
                continue
            try:
                fecha = date.fromisoformat(valor)
            except ValueError:
                errores_filtro[nombre] = ["Usa el formato AAAA-MM-DD."]
                continue
            if nombre == "desde":
                queryset = queryset.filter(created_at__gte=_inicio_del_dia(fecha))
            else:
                queryset = queryset.filter(created_at__lt=_inicio_del_dia(fecha + timedelta(days=1)))
        if errores_filtro:
            raise serializers.ValidationError(errores_filtro)
        return queryset

    def _lectura(self, atencion):
        return self.serializer_lectura()(atencion, context=self.get_serializer_context()).data

    def create(self, request, *args, **kwargs):
        entrada = AtencionEscrituraSerializer(data=request.data, context=self.get_serializer_context())
        entrada.is_valid(raise_exception=True)
        atencion = entrada.save()
        self.auditar("create", atencion, f"Atención {atencion.number} registrada en {atencion.delegation.code}")
        ubicacion = request.build_absolute_uri(reverse("api:atencion-detail", args=[atencion.pk]))
        return Response(self._lectura(atencion), status=status.HTTP_201_CREATED, headers={"Location": ubicacion})

    def update(self, request, *args, **kwargs):
        parcial = kwargs.pop("partial", False)
        atencion = self.get_object()
        entrada = AtencionEscrituraSerializer(
            atencion, data=request.data, partial=parcial, context=self.get_serializer_context(),
        )
        entrada.is_valid(raise_exception=True)
        atencion = entrada.save()
        self.auditar("edit", atencion, f"Atención {atencion.number} modificada (estado {atencion.status})")
        return Response(self._lectura(atencion))

    @extend_schema(
        tags=["Atenciones"], summary="Opciones para registrar una atención",
        description=(
            "Delegaciones donde el usuario puede registrar, tipos de atención activos con sus sub "
            "atenciones y estados posibles. Requiere un permiso de Atenciones."
        ),
        responses={
            200: OpenApiResponse(inline_serializer("OpcionesAtencion", {
                "delegacion_fija": serializers.BooleanField(help_text="True si el perfil registra solo en su delegación."),
                "delegaciones": DelegacionResumenSerializer(many=True),
                "tipos": inline_serializer("OpcionTipo", {
                    "id": serializers.IntegerField(), "codigo": serializers.CharField(),
                    "nombre": serializers.CharField(), "sub_atenciones": SubAtencionResumenSerializer(many=True),
                }, many=True),
                "estados": inline_serializer("OpcionEstado", {
                    "codigo": serializers.CharField(), "nombre": serializers.CharField(),
                }, many=True),
            })),
            **errores(401, 403),
        },
    )
    @action(detail=False, methods=["get"], url_path="opciones", pagination_class=None)
    def opciones(self, request):
        fija = delegacion_fija(request.user)
        if fija is not None:
            delegaciones = [fija] if fija.status == "Activa" else []
        else:
            delegaciones = allowed_delegations(request.user)
        tipos = []
        for tipo in AttentionType.alive.filter(status="Activo").order_by("code"):
            subtipos = AttentionSubtype.alive.filter(attention_type=tipo, status="Activo").order_by("code")
            tipos.append({
                "id": tipo.pk, "codigo": tipo.code, "nombre": tipo.name,
                "sub_atenciones": SubAtencionResumenSerializer(subtipos, many=True).data,
            })
        return Response({
            "delegacion_fija": fija is not None,
            "delegaciones": DelegacionResumenSerializer(delegaciones, many=True).data,
            "tipos": tipos,
            "estados": [{"codigo": codigo, "nombre": nombre} for codigo, nombre in ESTADOS.items()],
        })


@esquema_vecinos
class VecinoViewSet(ViewSetSGR):
    """Consulta de vecinos (solo lectura) para registrar atenciones."""

    modulo = "attentions"
    etiqueta = "Vecino"
    queryset = Neighbor.alive.all()
    serializer_admin = VecinoAdminSerializer
    serializer_usuario = VecinoSerializer
    http_method_names = ["get", "head", "options"]
    acciones_permitidas = {"list": ("view", "create"), "retrieve": ("view", "create")}
    campos_busqueda = ("identifier", "full_name")
    campos_orden = {"id": "id", "nombre": "full_name"}
    orden_por_defecto = ("full_name",)

    def get_queryset(self):
        queryset = Neighbor.alive.all()
        if getattr(self, "swagger_fake_view", False):
            return queryset.none()
        if not self.es_admin():
            queryset = queryset.filter(status="Activo")
        return queryset
