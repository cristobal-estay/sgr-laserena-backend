"""Mantenedores por API: Delegaciones y Tipo de Atención (GET, POST, PUT, PATCH, DELETE)."""
from django.utils import timezone

from portal.models import AuditLog
from sgr_core.models import AttentionType, Delegation, RolePermission

from .base import APITestBase

DELEGACIONES = "/api/v1/delegaciones/"
TIPOS = "/api/v1/tipos-atencion/"


class DelegacionesAdminTests(APITestBase):
    def setUp(self):
        super().setUp()
        self.autenticar(self.admin)

    def test_listar_paginado_con_campos_de_administrador(self):
        resp = self.client.get(DELEGACIONES)
        self.assertEqual(resp.status_code, 200)
        datos = resp.json()
        self.assertEqual(set(datos), {"count", "next", "previous", "results"})
        self.assertEqual(datos["count"], 4)
        centro = next(d for d in datos["results"] if d["codigo"] == "DEL01")
        for campo in ("color", "descripcion", "total_funcionarios", "total_atenciones", "creado", "modificado"):
            self.assertIn(campo, centro)
        self.assertEqual(centro["total_atenciones"], 2)

    def test_crear_201(self):
        resp = self.client.post(DELEGACIONES, {
            "codigo": "del08", "nombre": "Prueba API", "direccion": "Calle 1", "color": "2E7D32",
        }, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        datos = resp.json()
        self.assertEqual(datos["codigo"], "DEL08")
        self.assertEqual(datos["color"], "#2E7D32")
        self.assertEqual(datos["comuna"], "La Serena")
        self.assertEqual(datos["estado"], "Activa")
        self.assertTrue(AuditLog.objects.filter(action="create", module="delegations").exists())

    def test_validaciones_400(self):
        datos = self.assertError(self.client.post(DELEGACIONES, {
            "codigo": "DEL01", "nombre": "Centro", "color": "rojo",
        }, format="json"), 400, "solicitud_invalida")
        self.assertEqual(datos["detalles"]["codigo"], ["Ya existe una delegación con este código."])
        self.assertEqual(datos["detalles"]["nombre"], ["Ya existe una delegación con este nombre."])
        self.assertIn("#RRGGBB", datos["detalles"]["color"][0])
        datos = self.assertError(self.client.post(DELEGACIONES, {}, format="json"), 400, "solicitud_invalida")
        self.assertIn("codigo", datos["detalles"])
        self.assertIn("nombre", datos["detalles"])

    def test_codigo_de_delegacion_eliminada(self):
        Delegation.objects.filter(pk=self.d3.pk).update(deleted_at=timezone.now())
        datos = self.assertError(self.client.post(DELEGACIONES, {"codigo": "DEL05", "nombre": "Otra"}, format="json"),
                                 400, "solicitud_invalida")
        self.assertIn("registro eliminado", datos["detalles"]["codigo"][0])

    def test_put_y_patch(self):
        url = f"{DELEGACIONES}{self.d3.pk}/"
        resp = self.client.put(url, {"codigo": "DEL05", "nombre": "La Pampa Alta", "comuna": "La Serena",
                                     "direccion": "", "estado": "Activa"}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["nombre"], "La Pampa Alta")
        resp = self.client.patch(url, {"estado": "Inactiva"}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["estado"], "Inactiva")
        self.assertEqual(resp.json()["nombre"], "La Pampa Alta")
        self.assertError(self.client.put(url, {"nombre": "Sin código"}, format="json"), 400, "solicitud_invalida")

    def test_eliminar_borrado_logico(self):
        url = f"{DELEGACIONES}{self.d3.pk}/"
        resp = self.client.delete(url)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("borrado lógico", resp.json()["mensaje"])
        self.d3.refresh_from_db()
        self.assertIsNotNone(self.d3.deleted_at)
        self.assertError(self.client.get(url), 404, "no_encontrado")

    def test_eliminar_con_datos_asociados_409(self):
        resp = self.client.delete(f"{DELEGACIONES}{self.d1.pk}/")
        self.assertError(resp, 409, "conflicto", "No se puede eliminar la delegación Centro")
        self.d1.refresh_from_db()
        self.assertIsNone(self.d1.deleted_at)

    def test_busqueda_sin_tildes_orden_y_filtros(self):
        resp = self.client.get(DELEGACIONES, {"search": "companias"})
        self.assertEqual([d["codigo"] for d in resp.json()["results"]], ["DEL04"])
        resp = self.client.get(DELEGACIONES, {"ordering": "-codigo"})
        self.assertEqual([d["codigo"] for d in resp.json()["results"]], ["DEL05", "DEL04", "DEL02", "DEL01"])
        self.assertError(self.client.get(DELEGACIONES, {"ordering": "clave"}), 400, "solicitud_invalida", "ordering")
        self.assertError(self.client.get(DELEGACIONES, {"estado": "Borrada"}), 400, "solicitud_invalida", "estado")
        self.assertEqual(self.client.get(DELEGACIONES, {"page_size": 2}).json()["next"].count("page=2"), 1)

    def test_no_existe_404(self):
        self.assertError(self.client.get(f"{DELEGACIONES}9999/"), 404, "no_encontrado")
        self.assertError(self.client.get(f"{DELEGACIONES}abc/"), 404, "no_encontrado")


class DelegacionesRolesTests(APITestBase):
    def test_coordinador_sin_permiso_403_y_auditado(self):
        self.autenticar(self.coordinador)
        self.assertError(self.client.get(DELEGACIONES), 403, "prohibido", "Delegaciones")
        self.assertError(self.client.post(DELEGACIONES, {"codigo": "DEL09", "nombre": "X"}, format="json"),
                         403, "prohibido")
        self.assertTrue(AuditLog.objects.filter(action="access_denied", module="delegations").exists())

    def test_perfil_usuario_con_permiso_ve_solo_campos_publicos_de_sus_delegaciones(self):
        RolePermission.objects.create(role=self.roles["ROL02"], module="delegations", action="view")
        self.autenticar(self.coordinador)
        resp = self.client.get(DELEGACIONES)
        self.assertEqual(resp.status_code, 200)
        filas = resp.json()["results"]
        self.assertEqual(sorted(d["codigo"] for d in filas), ["DEL01", "DEL02"])
        self.assertEqual(set(filas[0]), {"id", "codigo", "nombre", "comuna", "direccion", "estado"})
        self.assertError(self.client.get(f"{DELEGACIONES}{self.d3.pk}/"), 404, "no_encontrado")


class TiposAtencionTests(APITestBase):
    def test_coordinador_perfil_usuario_crea_y_edita_pero_no_elimina(self):
        self.autenticar(self.coordinador)
        resp = self.client.get(TIPOS)
        self.assertEqual(resp.status_code, 200)
        social = next(t for t in resp.json()["results"] if t["codigo"] == "TAT01")
        self.assertEqual(set(social), {"id", "codigo", "nombre", "descripcion", "estado", "sub_atenciones"})
        self.assertEqual([s["codigo"] for s in social["sub_atenciones"]], ["SAT01", "SAT02"])

        resp = self.client.post(TIPOS, {"codigo": "tat10", "nombre": "Medioambiente"}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        nuevo = resp.json()
        self.assertEqual(nuevo["codigo"], "TAT10")
        self.assertNotIn("creado", nuevo)
        resp = self.client.put(f"{TIPOS}{nuevo['id']}/", {
            "codigo": "TAT10", "nombre": "Medio ambiente", "descripcion": "Denuncias ambientales", "estado": "Activo",
        }, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertError(self.client.delete(f"{TIPOS}{nuevo['id']}/"), 403, "prohibido", "Eliminar")

    def test_administrador_ve_estadisticas_y_auditoria(self):
        self.autenticar(self.admin)
        social = self.client.get(f"{TIPOS}{self.social.pk}/").json()
        self.assertEqual(social["total_atenciones"], 2)
        self.assertIn("creado", social)

    def test_eliminar_tipo_con_sub_atenciones_409_y_tipo_libre_200(self):
        self.autenticar(self.admin)
        self.assertError(self.client.delete(f"{TIPOS}{self.social.pk}/"), 409, "conflicto", "sub atención")
        resp = self.client.delete(f"{TIPOS}{self.tipo_libre.pk}/")
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(AttentionType.alive.filter(pk=self.tipo_libre.pk).exists())

    def test_codigo_repetido_sin_distinguir_mayusculas(self):
        self.autenticar(self.admin)
        datos = self.assertError(self.client.post(TIPOS, {"codigo": "tat01", "nombre": "Otro"}, format="json"),
                                 400, "solicitud_invalida")
        self.assertEqual(datos["detalles"]["codigo"], ["Ya existe un tipo de atención con este código."])

    def test_funcionario_403(self):
        self.autenticar(self.funcionario)
        self.assertError(self.client.get(TIPOS), 403, "prohibido")
