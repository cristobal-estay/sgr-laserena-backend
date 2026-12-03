"""Paginación de los listados de la API."""
from rest_framework.pagination import PageNumberPagination


class Paginacion(PageNumberPagination):
    """20 registros por página; el cliente puede pedir hasta 100 con ``page_size``.

    El máximo evita que un solo request extraiga la base completa.
    """

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100
