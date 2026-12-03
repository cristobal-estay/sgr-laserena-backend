"""ViewSet base de la API: serializer por perfil, filtros, búsqueda y borrado lógico."""
from django.http import Http404
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.response import Response

from portal.audit import audit
from portal.crud.search import apply_search

from ..access import es_administrador
from ..exceptions import Conflicto


class ViewSetSGR(viewsets.ModelViewSet):
    """Comportamiento común de los recursos de la API.

    - ``modulo``: módulo de la matriz de permisos (lo usa ``ModuloPermiso``).
    - ``serializer_admin`` / ``serializer_usuario``: el serializer depende del
      perfil del usuario (protección de datos sensibles).
    - Listados con ``search`` (sin tildes ni mayúsculas, como la web),
      ``ordering`` y paginación.
    - ``DELETE`` hace borrado lógico (``deleted_at``) y aplica la misma regla de
      eliminación que la interfaz web: si el registro tiene datos asociados
      responde 409 Conflict.
    - Un registro que existe pero está fuera del alcance responde 404 (no se
      revela que existe) y el intento queda en la auditoría.
    """

    modulo = None
    etiqueta = "Registro"
    serializer_admin = None
    serializer_usuario = None
    campos_busqueda = ()
    campos_orden = {"id": "id"}
    orden_por_defecto = ("id",)
    regla_eliminacion = None
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    # ------------------------------------------------------------------
    # Perfil y serializer
    # ------------------------------------------------------------------
    def es_admin(self):
        if not hasattr(self, "_es_admin"):
            self._es_admin = es_administrador(self.request.user)
        return self._es_admin

    def serializer_lectura(self):
        return self.serializer_admin if self.es_admin() else self.serializer_usuario

    def get_serializer_class(self):
        return self.serializer_lectura()

    # ------------------------------------------------------------------
    # Listado: filtros, orden y búsqueda
    # ------------------------------------------------------------------
    def filtrar(self, queryset, params):
        """Filtros propios de cada recurso (por defecto ninguno)."""
        return queryset

    def filter_queryset(self, queryset):
        if self.action != "list":
            return queryset
        params = self.request.query_params
        queryset = self.filtrar(queryset, params)
        return queryset.order_by(*self._orden(params))

    def _orden(self, params):
        valor = (params.get("ordering") or "").strip()
        if not valor:
            return self.orden_por_defecto
        campos = []
        for parte in valor.split(","):
            parte = parte.strip()
            nombre = parte.lstrip("-")
            if nombre not in self.campos_orden:
                validos = ", ".join(sorted(self.campos_orden))
                raise serializers.ValidationError({
                    "ordering": [
                        f"Campo de orden no válido: «{nombre}». Usa {validos} "
                        "(con «-» delante para orden descendente)."
                    ],
                })
            campos.append(("-" if parte.startswith("-") else "") + self.campos_orden[nombre])
        return campos

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        termino = (request.query_params.get("search") or "").strip()
        if termino:
            queryset = apply_search(queryset, self.campos_busqueda, termino)
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    # ------------------------------------------------------------------
    # Registro puntual: 404 sin revelar registros ajenos
    # ------------------------------------------------------------------
    def get_object(self):
        try:
            return super().get_object()
        except Http404:
            pk = str(self.kwargs.get(self.lookup_url_kwarg or self.lookup_field, ""))
            model = self.get_queryset().model
            if pk.isdigit() and model.alive.filter(pk=pk).exists():
                audit(
                    self.request, "access_denied", module=self.modulo or "", object_repr=pk,
                    detail=f"API {self.request.method} {self.request.path} (fuera de alcance)",
                )
            raise

    # ------------------------------------------------------------------
    # Escrituras auditadas
    # ------------------------------------------------------------------
    def identificar(self, obj):
        return getattr(obj, "code", None) or getattr(obj, "number", None) or str(obj.pk)

    def auditar(self, accion, obj, detalle):
        audit(
            self.request, accion, module=self.modulo or "", object_repr=str(obj),
            detail=f"API: {detalle} ({self.request.user})",
        )

    def perform_create(self, serializer):
        obj = serializer.save()
        self.auditar("create", obj, f"{self.etiqueta} {self.identificar(obj)} creado")

    def perform_update(self, serializer):
        obj = serializer.save()
        self.auditar("edit", obj, f"{self.etiqueta} {self.identificar(obj)} modificado")

    def destroy(self, request, *args, **kwargs):
        obj = self.get_object()
        if self.regla_eliminacion is not None:
            motivo = self.regla_eliminacion(obj, request)
            if motivo:
                self.auditar("delete", obj, f"Bloqueado: {motivo}")
                raise Conflicto(motivo)
        obj.deleted_at = timezone.now()
        obj.save(update_fields=["deleted_at", "updated_at"])
        self.auditar("delete", obj, f"{self.etiqueta} {self.identificar(obj)} eliminado")
        return Response(
            {
                "mensaje": (
                    f"{self.etiqueta} {self.identificar(obj)}: registro eliminado "
                    "(borrado lógico; se conserva en el historial)."
                ),
            },
            status=status.HTTP_200_OK,
        )
