"""Opciones de estado que la documentación OpenAPI muestra como enumeraciones."""
from operaciones.models import Attention
from sgr_core.models import CATALOG_STATUS_CHOICES, DELEGATION_STATUS_CHOICES

ESTADOS_DELEGACION = DELEGATION_STATUS_CHOICES
ESTADOS_CATALOGO = CATALOG_STATUS_CHOICES
ESTADOS_ATENCION = Attention.AttentionStatus.choices
