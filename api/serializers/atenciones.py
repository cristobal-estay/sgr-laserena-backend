"""Serializers de la transacción Atenciones y de la consulta de Vecinos.

Protección de datos sensibles (perfil Usuario):

- Vecino: solo nombre y RUT enmascarado (``**.***.111-1``); nunca teléfono
  ni correo.
- Responsable: solo el nombre; nunca el correo ni el nombre de usuario.
- Evidencias: solo si existen, sin la URL del archivo.

El perfil Administrador recibe los datos completos. Para registrar y modificar
se usa ``AtencionEscrituraSerializer``, con las mismas reglas de negocio que el
formulario web (``AttentionForm``).
"""
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from operaciones.models import Attention, Neighbor
from sgr_core.models import AttentionSubtype, AttentionType, Delegation

from ..access import delegacion_fija, enmascarar_rut, ids_delegaciones_permitidas, nombre_visible
from .comun import DelegacionResumenSerializer, SubAtencionResumenSerializer, TipoResumenSerializer


# ============================================================
# Vecinos (solo lectura)
# ============================================================

class VecinoSerializer(serializers.ModelSerializer):
    """Vecino (perfil Usuario): nombre y RUT enmascarado."""

    nombre = serializers.CharField(source="full_name", read_only=True)
    rut = serializers.SerializerMethodField(help_text="RUT enmascarado: solo los 3 últimos dígitos y el verificador.")

    class Meta:
        model = Neighbor
        fields = ("id", "nombre", "rut")

    @extend_schema_field(OpenApiTypes.STR)
    def get_rut(self, obj):
        return enmascarar_rut(obj.identifier)


class VecinoAdminSerializer(serializers.ModelSerializer):
    """Vecino (perfil Administrador): datos de contacto completos."""

    rut = serializers.CharField(source="identifier", read_only=True)
    nombre = serializers.CharField(source="full_name", read_only=True)
    telefono = serializers.CharField(source="phone", read_only=True)
    correo = serializers.CharField(source="email", read_only=True)
    estado = serializers.CharField(source="status", read_only=True)

    class Meta:
        model = Neighbor
        fields = ("id", "rut", "nombre", "telefono", "correo", "estado")


# ============================================================
# Atenciones: lectura
# ============================================================

class ResponsableSerializer(serializers.Serializer):
    """Funcionario responsable (perfil Usuario): solo el nombre."""

    nombre = serializers.SerializerMethodField()

    @extend_schema_field(OpenApiTypes.STR)
    def get_nombre(self, obj):
        return nombre_visible(obj)


class ResponsableAdminSerializer(ResponsableSerializer):
    """Funcionario responsable (perfil Administrador)."""

    id = serializers.IntegerField(read_only=True)
    usuario = serializers.CharField(source="username", read_only=True)
    correo = serializers.CharField(source="email", read_only=True)


class AtencionSerializer(serializers.ModelSerializer):
    """Atención (perfil Usuario): información operacional sin datos sensibles."""

    numero = serializers.CharField(source="number", read_only=True, help_text="Número correlativo, por ejemplo ATN-0015.")
    fecha = serializers.DateTimeField(source="created_at", read_only=True, help_text="Fecha y hora de registro.")
    estado = serializers.CharField(source="status", read_only=True, help_text="received, in_progress o resolved.")
    estado_nombre = serializers.CharField(source="get_status_display", read_only=True)
    delegacion = DelegacionResumenSerializer(source="delegation", read_only=True)
    tipo = TipoResumenSerializer(source="attention_type", read_only=True)
    sub_atencion = SubAtencionResumenSerializer(source="attention_subtype", read_only=True)
    descripcion = serializers.CharField(source="description", read_only=True)
    vecino = VecinoSerializer(source="neighbor", read_only=True)
    responsable = ResponsableSerializer(source="responsible", read_only=True)
    tiene_evidencia = serializers.SerializerMethodField(help_text="Si tiene imagen de evidencia.")
    tiene_adjunto = serializers.SerializerMethodField(help_text="Si tiene documento de respaldo.")

    class Meta:
        model = Attention
        fields = (
            "id", "numero", "fecha", "estado", "estado_nombre", "delegacion", "tipo",
            "sub_atencion", "descripcion", "vecino", "responsable", "tiene_evidencia", "tiene_adjunto",
        )

    @extend_schema_field(OpenApiTypes.BOOL)
    def get_tiene_evidencia(self, obj):
        return bool(obj.evidence_image)

    @extend_schema_field(OpenApiTypes.BOOL)
    def get_tiene_adjunto(self, obj):
        return bool(obj.attachment)


class AtencionAdminSerializer(AtencionSerializer):
    """Atención (perfil Administrador): datos completos del vecino y del responsable."""

    vecino = VecinoAdminSerializer(source="neighbor", read_only=True)
    responsable = ResponsableAdminSerializer(source="responsible", read_only=True)
    evidencia = serializers.SerializerMethodField(help_text="URL de la imagen de evidencia (o null).")
    adjunto = serializers.SerializerMethodField(help_text="URL del documento de respaldo (o null).")
    modificado = serializers.DateTimeField(source="updated_at", read_only=True)

    class Meta(AtencionSerializer.Meta):
        fields = AtencionSerializer.Meta.fields + ("evidencia", "adjunto", "modificado")

    def _url(self, archivo):
        if not archivo:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(archivo.url) if request is not None else archivo.url

    @extend_schema_field(OpenApiTypes.URI)
    def get_evidencia(self, obj):
        return self._url(obj.evidence_image)

    @extend_schema_field(OpenApiTypes.URI)
    def get_adjunto(self, obj):
        return self._url(obj.attachment)


# ============================================================
# Atenciones: registrar y modificar
# ============================================================

def _id_relacionado(entidad, queryset, **kwargs):
    return serializers.PrimaryKeyRelatedField(
        queryset=queryset,
        error_messages={
            "required": f"Indica el id de {entidad}.",
            "does_not_exist": f"No existe {entidad} con id {{pk_value}}.",
            "incorrect_type": f"El id de {entidad} debe ser un número entero.",
            "null": f"Indica el id de {entidad}.",
        },
        **kwargs,
    )


class AtencionEscrituraSerializer(serializers.Serializer):
    """Datos para registrar (POST) o modificar (PUT/PATCH) una atención.

    Reglas (las mismas del formulario web):

    - Al registrar: ``vecino``, ``tipo``, ``sub_atencion`` y ``descripcion`` son
      obligatorios. La ``delegacion`` es fija para Delegado y Funcionario; el
      Coordinador y el Administrador la eligen entre las permitidas. El número,
      la fecha, el responsable y el estado («Ingresada») se asignan solos.
    - Al modificar: no se cambian el vecino ni la delegación; el estado sí.
    - Tipo y sub atención activos, y la sub atención debe pertenecer al tipo.
    - Descripción entre 10 y 500 caracteres.
    """

    vecino = _id_relacionado(
        "un vecino", Neighbor.alive.all(), required=False,
        help_text="Id del vecino o solicitante (búscalo en /api/v1/vecinos/). Solo al registrar.",
    )
    delegacion = _id_relacionado(
        "una delegación", Delegation.alive.all(), required=False,
        help_text="Id de la delegación. Solo al registrar y solo Coordinador o Administrador.",
    )
    tipo = _id_relacionado("un tipo de atención", AttentionType.alive.all(), help_text="Id del tipo de atención.")
    sub_atencion = _id_relacionado(
        "una sub atención", AttentionSubtype.alive.all(), help_text="Id de la sub atención (del mismo tipo).",
    )
    descripcion = serializers.CharField(help_text="Descripción de la solicitud (10 a 500 caracteres).")
    estado = serializers.ChoiceField(
        choices=Attention.AttentionStatus.choices, required=False,
        help_text="Solo al modificar: received (Ingresada), in_progress (En gestión) o resolved (Resuelta).",
    )

    def validate_descripcion(self, value):
        texto = value.strip()
        if len(texto) < 10:
            raise serializers.ValidationError("Describe la solicitud con al menos 10 caracteres.")
        if len(texto) > 500:
            raise serializers.ValidationError("La descripción no puede superar los 500 caracteres.")
        return texto

    def validate(self, attrs):
        user = self.context["request"].user
        instancia = self.instance
        errores = {}

        if instancia is None:
            self._validar_registro(user, attrs, errores)
        else:
            self._validar_modificacion(instancia, attrs, errores)

        tipo = attrs.get("tipo", getattr(instancia, "attention_type", None))
        sub = attrs.get("sub_atencion", getattr(instancia, "attention_subtype", None))
        if tipo is not None and tipo.status != "Activo":
            errores["tipo"] = ["El tipo de atención no está activo."]
        if sub is not None:
            if sub.status != "Activo":
                errores["sub_atencion"] = ["La sub atención no está activa."]
            elif tipo is not None and sub.attention_type_id != tipo.pk:
                errores["sub_atencion"] = ["La sub atención no pertenece al tipo seleccionado."]

        if errores:
            raise serializers.ValidationError(errores)
        return attrs

    def _validar_registro(self, user, attrs, errores):
        if "estado" in attrs:
            errores["estado"] = ["El estado se asigna automáticamente («Ingresada») al registrar la atención."]
        vecino = attrs.get("vecino")
        if vecino is None:
            errores["vecino"] = ["Indica el id del vecino o solicitante (búscalo en /api/v1/vecinos/)."]
        elif vecino.status != "Activo":
            errores["vecino"] = ["El vecino no está activo."]

        fija = delegacion_fija(user)
        pedida = attrs.get("delegacion")
        if fija is not None:
            if pedida is not None and pedida.pk != fija.pk:
                errores["delegacion"] = [f"Tu perfil registra atenciones solo en tu delegación ({fija.code})."]
            elif fija.status != "Activa":
                errores["delegacion"] = ["Tu delegación no está activa, no puedes registrar atenciones."]
            attrs["delegacion"] = fija
        elif pedida is None:
            errores["delegacion"] = ["Indica el id de la delegación de la atención."]
        elif pedida.status != "Activa":
            errores["delegacion"] = ["No se puede registrar una atención en una delegación Inactiva."]
        elif pedida.pk not in ids_delegaciones_permitidas(user):
            errores["delegacion"] = ["No puedes registrar atenciones en esa delegación."]

    def _validar_modificacion(self, instancia, attrs, errores):
        if "vecino" in attrs and attrs["vecino"].pk != instancia.neighbor_id:
            errores["vecino"] = ["No se puede cambiar el vecino de una atención registrada."]
        if "delegacion" in attrs and attrs["delegacion"].pk != instancia.delegation_id:
            errores["delegacion"] = ["No se puede cambiar la delegación de una atención registrada."]
        if instancia.delegation.status != "Activa":
            errores["general"] = ["La delegación de esta atención ya no está activa."]
        if not self.partial and "estado" not in attrs:
            errores["estado"] = ["Este campo es requerido."]

    def create(self, validated_data):
        atencion = Attention(
            neighbor=validated_data["vecino"],
            delegation=validated_data["delegacion"],
            attention_type=validated_data["tipo"],
            attention_subtype=validated_data["sub_atencion"],
            description=validated_data["descripcion"],
            responsible=self.context["request"].user,
        )
        atencion.save()  # asigna el número ATN-0000 dentro de una transacción
        return atencion

    def update(self, instance, validated_data):
        campos = {
            "tipo": "attention_type",
            "sub_atencion": "attention_subtype",
            "descripcion": "description",
            "estado": "status",
        }
        for origen, destino in campos.items():
            if origen in validated_data:
                setattr(instance, destino, validated_data[origen])
        instance.save()
        return instance
