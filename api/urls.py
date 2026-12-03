"""Rutas de la API RESTful (Evaluación 4), montadas en /api/ por config/urls.py.

- /api/v1/...      recursos y autenticación JWT
- /api/docs/       Swagger UI (botón Authorize)
- /api/redoc/      ReDoc
- /api/schema/     esquema OpenAPI 3
"""
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from rest_framework.routers import SimpleRouter

from .views.atenciones import AtencionViewSet, VecinoViewSet
from .views.auth import LogoutView, PerfilView, RefreshView, TokenView, VerifyView
from .views.catalogos import DelegacionViewSet, TipoAtencionViewSet
from .views.raiz import no_encontrado, raiz

app_name = "api"

router = SimpleRouter()
router.register("delegaciones", DelegacionViewSet, basename="delegacion")
router.register("tipos-atencion", TipoAtencionViewSet, basename="tipo-atencion")
router.register("atenciones", AtencionViewSet, basename="atencion")
router.register("vecinos", VecinoViewSet, basename="vecino")

v1 = [
    path("", raiz, name="raiz"),
    path("auth/token/", TokenView.as_view(), name="token"),
    path("auth/token/refresh/", RefreshView.as_view(), name="token-refresh"),
    path("auth/token/verify/", VerifyView.as_view(), name="token-verify"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    path("auth/perfil/", PerfilView.as_view(), name="perfil"),
    *router.urls,
]

urlpatterns = [
    path("v1/", include(v1)),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="api:schema"), name="docs"),
    path("redoc/", SpectacularRedocView.as_view(url_name="api:schema"), name="redoc"),
    # Rutas inexistentes bajo /api/: 404 en JSON (las que no terminan en «/»
    # las redirige APPEND_SLASH hasta aquí).
    re_path(r"^(?P<ruta>.*/)$", no_encontrado),
]
