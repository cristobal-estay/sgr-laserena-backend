"""Autenticación JWT (SimpleJWT): token, refresh, verificación, cierre de sesión y seguridad."""
from datetime import timedelta

import jwt
from django.urls import reverse
from rest_framework_simplejwt.tokens import AccessToken

from portal.models import AuditLog

from .base import DEMO_PASSWORD, APITestBase

TOKEN = "/api/v1/auth/token/"
REFRESH = "/api/v1/auth/token/refresh/"
VERIFY = "/api/v1/auth/token/verify/"
LOGOUT = "/api/v1/auth/logout/"
PERFIL = "/api/v1/auth/perfil/"


class TokenTests(APITestBase):
    def _token(self, username, password=DEMO_PASSWORD):
        return self.client.post(TOKEN, {"username": username, "password": password}, format="json")

    def test_obtener_token_con_usuario(self):
        resp = self._token("admin")
        self.assertEqual(resp.status_code, 200)
        datos = resp.json()
        for clave in ("access", "refresh", "tipo", "expira_en", "perfil", "rol"):
            self.assertIn(clave, datos)
        self.assertEqual(datos["tipo"], "Bearer")
        self.assertEqual(datos["expira_en"], 15 * 60)
        self.assertEqual(datos["perfil"], "administrador")
        self.assertEqual(datos["rol"], {"codigo": "ROL01", "nombre": "Superadministrador"})
        self.assertTrue(AuditLog.objects.filter(action="api_login", user=self.admin.user).exists())

    def test_obtener_token_con_correo(self):
        resp = self._token("funcionario@example.test")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["perfil"], "usuario")
        self.assertEqual(resp.json()["rol"]["codigo"], "ROL04")

    def test_superusuario_se_muestra_con_su_grupo(self):
        from portal.tests.helpers import make_user
        from sgr_core.groups import sync_user_groups

        root = make_user("root", is_superuser=True, is_staff=True)
        sync_user_groups(root, self.roles["ROL01"])
        resp = self._token("root")
        self.assertEqual(resp.json()["perfil"], "administrador")
        self.assertEqual(resp.json()["rol"]["codigo"], "ROL01")

    def test_payload_sin_datos_sensibles(self):
        access = self._token("funcionario").json()["access"]
        payload = jwt.decode(access, options={"verify_signature": False})
        self.assertEqual(
            set(payload) - {"token_type", "exp", "iat", "jti", "user_id", "perfil", "rol", "iss"}, set(),
        )
        self.assertEqual(payload["iss"], "sgr-laserena")
        self.assertNotIn("funcionario@example.test", str(payload))

    def test_credenciales_incorrectas_401(self):
        resp = self._token("admin", "claveMala1")
        self.assertError(resp, 401, "no_autenticado", "Usuario o contraseña incorrectos.")
        self.assertTrue(AuditLog.objects.filter(action="api_login_failed").exists())

    def test_faltan_campos_400(self):
        resp = self.client.post(TOKEN, {"username": "admin"}, format="json")
        datos = self.assertError(resp, 400, "solicitud_invalida")
        self.assertIn("password", datos["detalles"])

    def test_cuenta_inactiva(self):
        resp = self._token("inactivo")
        self.assertError(resp, 401, "no_autenticado", "Tu cuenta está inactiva")

    def test_usuario_sin_rol_no_recibe_token(self):
        resp = self._token("sinrol")
        self.assertError(resp, 403, "prohibido", "rol activo")

    def test_bloqueo_tras_5_intentos_incluso_con_la_clave_correcta(self):
        for _ in range(4):
            self.assertEqual(self._token("delegado", "Mala123x").status_code, 401)
        self.assertError(self._token("delegado", "Mala123x"), 429, "demasiadas_solicitudes", "límite de intentos")
        self.assertError(self._token("delegado"), 429, "demasiadas_solicitudes", "límite de intentos")

    def test_bloqueo_compartido_con_el_login_web(self):
        for _ in range(3):
            self.client.post(reverse("login"), {"username": "delegado", "password": "Mala123x"})
        self.assertEqual(self._token("delegado", "Mala123x").status_code, 401)
        self.assertEqual(self._token("delegado", "Mala123x").status_code, 429)
        self.assertEqual(self._token("delegado").status_code, 429)

    def test_limite_de_solicitudes_del_endpoint_de_tokens(self):
        for _ in range(10):
            self.assertEqual(self._token("admin").status_code, 200)
        resp = self._token("admin")
        self.assertError(resp, 429, "demasiadas_solicitudes", "segundos")
        self.assertIn("Retry-After", resp)


class RefreshVerifyLogoutTests(APITestBase):
    def _par(self, username="funcionario"):
        return self.client.post(TOKEN, {"username": username, "password": DEMO_PASSWORD}, format="json").json()

    def test_refresh_entrega_nuevo_par_y_revoca_el_anterior(self):
        par = self._par()
        resp = self.client.post(REFRESH, {"refresh": par["refresh"]}, format="json")
        self.assertEqual(resp.status_code, 200)
        nuevo = resp.json()
        self.assertIn("access", nuevo)
        self.assertIn("refresh", nuevo)
        self.assertNotEqual(nuevo["refresh"], par["refresh"])
        # El refresh usado quedó en la lista negra.
        reuso = self.client.post(REFRESH, {"refresh": par["refresh"]}, format="json")
        self.assertError(reuso, 401, "no_autenticado", "El token no es válido o expiró")
        # El nuevo access sirve en un endpoint protegido.
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {nuevo['access']}")
        self.assertEqual(self.client.get(PERFIL).status_code, 200)

    def test_refresh_invalido(self):
        self.assertError(self.client.post(REFRESH, {"refresh": "abc"}, format="json"), 401, "no_autenticado")

    def test_verify(self):
        par = self._par()
        resp = self.client.post(VERIFY, {"token": par["access"]}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["valido"], True)
        self.assertError(self.client.post(VERIFY, {"token": "x.y.z"}, format="json"), 401, "no_autenticado")

    def test_logout_revoca_el_refresh(self):
        par = self._par()
        resp = self.client.post(LOGOUT, {"refresh": par["refresh"]}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("revocado", resp.json()["mensaje"])
        self.assertError(self.client.post(REFRESH, {"refresh": par["refresh"]}, format="json"), 401, "no_autenticado")


class EndpointsProtegidosTests(APITestBase):
    def test_sin_token_401_con_cabecera_bearer(self):
        resp = self.client.get("/api/v1/atenciones/")
        self.assertError(resp, 401, "no_autenticado", "Authorization: Bearer")
        self.assertIn("Bearer", resp["WWW-Authenticate"])

    def test_token_mal_formado_401(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer no-es-un-token")
        self.assertError(self.client.get("/api/v1/atenciones/"), 401, "no_autenticado", "El token no es válido")

    def test_token_expirado_401(self):
        token = AccessToken.for_user(self.funcionario.user)
        token.set_exp(lifetime=-timedelta(seconds=1))
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertError(self.client.get("/api/v1/atenciones/"), 401, "no_autenticado", "expiró")

    def test_refresh_no_sirve_como_access(self):
        par = self.client.post(TOKEN, {"username": "funcionario", "password": DEMO_PASSWORD}, format="json").json()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {par['refresh']}")
        self.assertError(self.client.get("/api/v1/atenciones/"), 401, "no_autenticado")

    def test_cuenta_desactivada_despues_de_emitir_el_token(self):
        self.autenticar(self.funcionario)
        self.funcionario.user.is_active = False
        self.funcionario.user.save(update_fields=["is_active"])
        self.assertEqual(self.client.get("/api/v1/atenciones/").status_code, 401)

    def test_rol_inactivo_403(self):
        self.autenticar(self.funcionario)
        rol = self.roles["ROL04"]
        rol.status = "Inactivo"
        rol.save(update_fields=["status"])
        self.assertError(self.client.get("/api/v1/atenciones/"), 403, "prohibido", "rol activo")


class PerfilTests(APITestBase):
    def test_perfil_administrador_incluye_correo(self):
        self.autenticar(self.admin)
        datos = self.client.get(PERFIL).json()
        self.assertEqual(datos["perfil"], "administrador")
        self.assertEqual(datos["correo"], "admin@example.test")
        self.assertEqual(datos["grupo"], "ROL01 · Superadministrador")
        self.assertIn("delegations.delete", datos["permisos"])

    def test_perfil_usuario_sin_correo(self):
        self.autenticar(self.funcionario)
        datos = self.client.get(PERFIL).json()
        self.assertEqual(datos["perfil"], "usuario")
        self.assertNotIn("correo", datos)
        self.assertEqual(datos["permisos"], ["attentions.create", "attentions.export", "attentions.view", "tasks.view"])
        self.assertEqual([d["codigo"] for d in datos["delegaciones"]], ["DEL01"])
