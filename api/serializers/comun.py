"""Serializers compartidos: resúmenes anidados y esquemas de respuesta comunes."""
from rest_framework import serializers

from sgr_core.models import AttentionSubtype, AttentionType, Delegation


class ErrorSerializer(serializers.Serializer):
    """Forma de todas las respuestas de error (solo documentación)."""

    estado = serializers.IntegerField(help_text="Código HTTP de la respuesta.")
    error = serializers.CharField(help_text="Código corto del error, por ejemplo «solicitud_invalida».")
    mensaje = serializers.CharField(help_text="Descripción legible del problema.")
    detalles = serializers.DictField(
        required=False,
        help_text="Errores por campo (solo en validaciones). La clave «general» agrupa los errores que no son de un campo.",
    )


class MensajeSerializer(serializers.Serializer):
    """Respuesta con un mensaje (por ejemplo al eliminar)."""

    mensaje = serializers.CharField()


class DelegacionResumenSerializer(serializers.ModelSerializer):
    codigo = serializers.CharField(source="code", read_only=True)
    nombre = serializers.CharField(source="name", read_only=True)

    class Meta:
        model = Delegation
        fields = ("id", "codigo", "nombre")


class TipoResumenSerializer(serializers.ModelSerializer):
    codigo = serializers.CharField(source="code", read_only=True)
    nombre = serializers.CharField(source="name", read_only=True)

    class Meta:
        model = AttentionType
        fields = ("id", "codigo", "nombre")


class SubAtencionResumenSerializer(serializers.ModelSerializer):
    codigo = serializers.CharField(source="code", read_only=True)
    nombre = serializers.CharField(source="name", read_only=True)

    class Meta:
        model = AttentionSubtype
        fields = ("id", "codigo", "nombre")
