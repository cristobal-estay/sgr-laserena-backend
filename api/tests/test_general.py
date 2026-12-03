"""Respuestas JSON, errores, raíz de la API y documentación Swagger/OpenAPI."""
from io import StringIO
from unittest import mock

from django.contrib.auth.models import AnonymousUser
from django.core.management import call_command
from django.test import RequestFactory

from api.views.catalogos import DelegacionViewSet
from portal.error_views import error_404, error_500

from .base import APITestBase


class RespuestasJsonTests(APITestBase):
    def test_respuestas_declaran_utf8(self):
        """Los clientes como PowerShell 5.1 leen bien los acentos."""
        self.autenticar(self.admin)
        resp = self.client.get("/api/v1/delegaciones/", {"search": "companias"})
        self.assertEqual(resp["Content-Type"], "application/json; charset=utf-8")
        self.assertIn("Las Compañías".encode("utf-8"), resp.content)

    def test_raiz_publica_con_enlaces(self):
        datos = self.client.get("/api/v1/").json()
        self.assertIn("/api/docs/", datos["documentacion"]["swagger"])
        self.assertIn("/api/v1/auth/token/", datos["autenticacion"]["token"])
        self.assertIn("/api/v1/atenciones/", datos["recursos"]["atenciones"])

    def test_ruta_inexistente_404_json(self):
        self.assertError(self.client.get("/api/v1/nada/"), 404, "no_encontrado", "/api/v1/nada/")
        resp = self.client.get("/api/v1/nada", follow=True)  # APPEND_SLASH -> 404 JSON
        self.assertError(resp, 404, "no_encontrado")

    def test_json_mal_formado_400(self):
        self.autenticar(self.admin)
        resp = self.client.post("/api/v1/delegaciones/", data='{"codigo": "DEL09",', content_type="application/json")
        self.assertError(resp, 400, "solicitud_invalida", "no es un JSON válido")

    def test_formulario_en_vez_de_json_415(self):
        self.autenticar(self.admin)
        resp = self.client.post("/api/v1/delegaciones/", data={"codigo": "DEL09"}, format="multipart")
        self.assertError(resp, 415, "tipo_de_contenido_no_soportado")

    def test_error_interno_500_sin_detalles_internos(self):
        self.autenticar(self.admin)
        with mock.patch.object(DelegacionViewSet, "list", side_effect=RuntimeError("detalle secreto")):
            with self.assertLogs("api", level="ERROR"):
                resp = self.client.get("/api/v1/delegaciones/")
        self.assertError(resp, 500, "error_interno", "El incidente quedó registrado")
        self.assertNotIn("detalle secreto", resp.content.decode())

    def test_vistas_de_error_de_django_en_json_bajo_api(self):
        factory = RequestFactory()
        self.assertEqual(error_404(factory.get("/api/v1/x/"))["Content-Type"], "application/json; charset=utf-8")
        self.assertEqual(error_500(factory.get("/api/v1/x/")).status_code, 500)
        web = factory.get("/delegaciones/x/")
        web.user = AnonymousUser()
        self.assertIn("text/html", error_404(web)["Content-Type"])


class SwaggerTests(APITestBase):
    def test_esquema_openapi_con_jwt_y_endpoints(self):
        resp = self.client.get("/api/schema/?format=json")
        self.assertEqual(resp.status_code, 200)
        esquema = resp.json()
        self.assertEqual(esquema["components"]["securitySchemes"]["jwtAuth"]["scheme"], "bearer")
        rutas = esquema["paths"]
        for ruta in ("/api/v1/auth/token/", "/api/v1/auth/token/refresh/", "/api/v1/delegaciones/",
                     "/api/v1/delegaciones/{id}/", "/api/v1/tipos-atencion/{id}/", "/api/v1/atenciones/",
                     "/api/v1/atenciones/opciones/", "/api/v1/vecinos/"):
            self.assertIn(ruta, rutas)
        self.assertLessEqual({"get", "put", "patch", "delete"}, set(rutas["/api/v1/delegaciones/{id}/"]))
        self.assertLessEqual({"get", "post"}, set(rutas["/api/v1/delegaciones/"]))
        crear = rutas["/api/v1/atenciones/"]["post"]
        self.assertIn("examples", crear["requestBody"]["content"]["application/json"])
        self.assertIn("409", rutas["/api/v1/delegaciones/{id}/"]["delete"]["responses"])

    def test_swagger_ui_sin_cdn(self):
        resp = self.client.get("/api/docs/")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        self.assertIn("swagger-ui", html)
        self.assertIn("drf_spectacular_sidecar", html)
        self.assertNotIn("cdn.jsdelivr.net", html)
        self.assertEqual(self.client.get("/api/redoc/").status_code, 200)

    def test_esquema_valido_sin_advertencias(self):
        salida = StringIO()
        call_command("spectacular", "--validate", "--fail-on-warn", stdout=salida)
        self.assertIn("openapi: 3", salida.getvalue())
