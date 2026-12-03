"""Serializers de los mantenedores: Delegaciones y Tipo de Atención.

Cada mantenedor tiene dos serializers con **lista explícita de campos** (nunca
``__all__``, para no exponer por accidente un campo nuevo):

- ``...Serializer``: perfil Usuario, solo campos públicos.
- ``...AdminSerializer``: perfil Administrador, agrega los campos internos
  (descripción, color, estadísticas y fechas de auditoría).

Las validaciones son las mismas de los formularios web (``portal/crud/forms.py``):
código único en mayúsculas (también frente a registros eliminados), nombre
obligatorio y color con formato #RRGGBB.
"""
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from portal.crud.forms import DELETED_IN_USE, HEX_COLOR
from sgr_core.models import (
    CATALOG_STATUS_CHOICES,
    DELEGATION_STATUS_CHOICES,
    AttentionSubtype,
    AttentionType,
    Delegation,
)


def validar_codigo_unico(model, codigo, instancia, mensaje_vigente):
    """Código normalizado (mayúsculas) y único entre vigentes y eliminados.

    Con el borrado lógico el registro eliminado sigue en la tabla, así que su
    código sigue ocupado: el mensaje lo explica igual que la interfaz web.
    """
    codigo = (codigo or "").strip().upper()
    if not codigo:
        raise serializers.ValidationError("Ingresa el código.")
    usados = model.objects.filter(code__iexact=codigo)
    if instancia is not None:
        usados = usados.exclude(pk=instancia.pk)
    if usados.exists():
        if usados.filter(deleted_at__isnull=True).exists():
            raise serializers.ValidationError(mensaje_vigente)
        raise serializers.ValidationError(DELETED_IN_USE.format("Ese código", " Usa otro código."))
    return codigo


# ============================================================
# Mantenedor 1: Delegaciones
# ============================================================

class DelegacionSerializer(serializers.ModelSerializer):
    """Delegación (perfil Usuario): campos públicos."""

    codigo = serializers.CharField(
        source="code", max_length=8,
        help_text="Código único, por ejemplo DEL08. Se guarda en mayúsculas.",
    )
    nombre = serializers.CharField(source="name", max_length=50, help_text="Nombre de la delegación (único).")
    comuna = serializers.CharField(
        source="commune", max_length=80, required=False,
        help_text="Comuna. Si no se envía queda «La Serena».",
    )
    direccion = serializers.CharField(
        source="address", max_length=200, required=False, allow_blank=True,
        help_text="Dirección de la oficina municipal.",
    )
    estado = serializers.ChoiceField(
        source="status", choices=DELEGATION_STATUS_CHOICES, required=False,
        help_text="Activa o Inactiva (por defecto Activa).",
    )

    class Meta:
        model = Delegation
        fields = ("id", "codigo", "nombre", "comuna", "direccion", "estado")

    def validate_codigo(self, value):
        return validar_codigo_unico(
            Delegation, value, self.instance, "Ya existe una delegación con este código.",
        )

    def validate_nombre(self, value):
        nombre = value.strip()
        usados = Delegation.alive.filter(name__iexact=nombre)
        if self.instance is not None:
            usados = usados.exclude(pk=self.instance.pk)
        if usados.exists():
            raise serializers.ValidationError("Ya existe una delegación con este nombre.")
        return nombre


class DelegacionAdminSerializer(DelegacionSerializer):
    """Delegación (perfil Administrador): todos los campos."""

    descripcion = serializers.CharField(
        source="description", required=False, allow_blank=True, allow_null=True,
        help_text="Descripción interna de la delegación.",
    )
    color = serializers.CharField(
        max_length=7, required=False, allow_blank=True,
        help_text="Color distintivo en formato #RRGGBB, por ejemplo #2E7D32.",
    )
    total_funcionarios = serializers.SerializerMethodField(help_text="Funcionarios asignados a la delegación.")
    total_atenciones = serializers.SerializerMethodField(help_text="Atenciones registradas en la delegación.")
    creado = serializers.DateTimeField(source="created_at", read_only=True)
    modificado = serializers.DateTimeField(source="updated_at", read_only=True)

    class Meta(DelegacionSerializer.Meta):
        fields = DelegacionSerializer.Meta.fields + (
            "descripcion", "color", "total_funcionarios", "total_atenciones", "creado", "modificado",
        )

    def validate_color(self, value):
        color = (value or "").strip()
        if color and not color.startswith("#"):
            color = f"#{color}"
        if color:
            HEX_COLOR(color)
        return color

    @extend_schema_field(OpenApiTypes.INT)
    def get_total_funcionarios(self, obj):
        valor = getattr(obj, "num_funcionarios", None)
        if valor is None:
            valor = obj.employees.filter(deleted_at__isnull=True).count()
        return valor

    @extend_schema_field(OpenApiTypes.INT)
    def get_total_atenciones(self, obj):
        valor = getattr(obj, "num_atenciones", None)
        if valor is None:
            valor = obj.attentions.filter(deleted_at__isnull=True).count()
        return valor


# ============================================================
# Mantenedor 2: Tipo de Atención
# ============================================================

class SubAtencionSerializer(serializers.ModelSerializer):
    codigo = serializers.CharField(source="code", read_only=True)
    nombre = serializers.CharField(source="name", read_only=True)
    estado = serializers.CharField(source="status", read_only=True)

    class Meta:
        model = AttentionSubtype
        fields = ("id", "codigo", "nombre", "estado")


class TipoAtencionSerializer(serializers.ModelSerializer):
    """Tipo de atención (perfil Usuario): campos públicos y sus sub atenciones."""

    codigo = serializers.CharField(
        source="code", max_length=8,
        help_text="Código único, por ejemplo TAT10. Se guarda en mayúsculas.",
    )
    nombre = serializers.CharField(source="name", max_length=100, help_text="Nombre del tipo de atención.")
    descripcion = serializers.CharField(
        source="description", required=False, allow_blank=True,
        help_text="Descripción del tipo de atención.",
    )
    estado = serializers.ChoiceField(
        source="status", choices=CATALOG_STATUS_CHOICES, required=False,
        help_text="Activo o Inactivo (por defecto Activo).",
    )
    sub_atenciones = serializers.SerializerMethodField(help_text="Sub atenciones vigentes del tipo.")

    class Meta:
        model = AttentionType
        fields = ("id", "codigo", "nombre", "descripcion", "estado", "sub_atenciones")

    def validate_codigo(self, value):
        return validar_codigo_unico(
            AttentionType, value, self.instance, "Ya existe un tipo de atención con este código.",
        )

    @extend_schema_field(SubAtencionSerializer(many=True))
    def get_sub_atenciones(self, obj):
        subtipos = [sub for sub in obj.subtypes.all() if sub.deleted_at is None]
        subtipos.sort(key=lambda sub: sub.code)
        return SubAtencionSerializer(subtipos, many=True).data


class TipoAtencionAdminSerializer(TipoAtencionSerializer):
    """Tipo de atención (perfil Administrador): agrega estadísticas y auditoría."""

    total_atenciones = serializers.SerializerMethodField(help_text="Atenciones registradas con este tipo.")
    creado = serializers.DateTimeField(source="created_at", read_only=True)
    modificado = serializers.DateTimeField(source="updated_at", read_only=True)

    class Meta(TipoAtencionSerializer.Meta):
        fields = TipoAtencionSerializer.Meta.fields + ("total_atenciones", "creado", "modificado")

    @extend_schema_field(OpenApiTypes.INT)
    def get_total_atenciones(self, obj):
        valor = getattr(obj, "num_atenciones", None)
        if valor is None:
            valor = obj.attentions.filter(deleted_at__isnull=True).count()
        return valor
