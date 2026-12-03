"""Transacción Atenciones por API: alcance por rol, reglas de negocio y datos sensibles."""
from django.utils import timezone

from operaciones.models import Attention
from portal.models import AuditLog

from .base import APITestBase

ATENCIONES = "/api/v1/atenciones/"
VECINOS = "/api/v1/vecinos/"


class AtencionesFuncionarioTests(APITestBase):
    def setUp(self):
        super().setUp()
        self.autenticar(self.funcionario)

    def _registrar(self, **extra):
        datos = {
            "vecino": self.maria.pk, "tipo": self.social.pk, "sub_atencion": self.ayuda.pk,
            "descripcion": "Vecina solicita ayuda social para su grupo familiar.",
        }
        datos.update(extra)
        return self.client.post(ATENCIONES, datos, format="json")

    def test_lista_solo_las_propias(self):
        filas = self.client.get(ATENCIONES).json()["results"]
        self.assertEqual([f["numero"] for f in filas], [self.a1.number])

    def test_atencion_ajena_404_y_auditada(self):
        self.assertError(self.client.get(f"{ATENCIONES}{self.a2.pk}/"), 404, "no_encontrado")
        self.assertTrue(AuditLog.objects.filter(action="access_denied", module="attentions").exists())

    def test_registrar_201_con_datos_protegidos(self):
        resp = self._registrar()
        self.assertEqual(resp.status_code, 201, resp.content)
        datos = resp.json()
        self.assertRegex(datos["numero"], r"^ATN-\d{4}$")
        self.assertEqual(datos["estado"], "received")
        self.assertEqual(datos["delegacion"]["codigo"], "DEL01")
        self.assertEqual(datos["responsable"], {"nombre": "Funcionario Centro"})
        self.assertEqual(datos["vecino"], {"id": self.maria.pk, "nombre": "María González Rojas", "rut": "**.***.111-1"})
        self.assertNotIn("+56911111111", resp.content.decode())
        self.assertNotIn("maria.gonzalez@ejemplo.cl", resp.content.decode())
        self.assertTrue(resp["Location"].endswith(f"{ATENCIONES}{datos['id']}/"))
        atencion = Attention.objects.get(pk=datos["id"])
        self.assertEqual(atencion.responsible, self.funcionario.user)
        self.assertTrue(AuditLog.objects.filter(action="create", module="attentions").exists())

    def test_reglas_de_negocio_400(self):
        casos = [
            ({"delegacion": self.d2.pk}, "delegacion", "solo en tu delegación"),
            ({"estado": "resolved"}, "estado", "automáticamente"),
            ({"sub_atencion": self.certificado.pk}, "sub_atencion", "no pertenece"),
            ({"tipo": self.tipo_inactivo.pk, "sub_atencion": self.sub_inactiva.pk}, "tipo", "no está activo"),
            ({"descripcion": "corta"}, "descripcion", "al menos 10"),
            ({"vecino": 9999}, "vecino", "No existe un vecino con id 9999."),
            ({"vecino": self.luis.pk}, "vecino", "no está activo"),
            ({"vecino": "uno"}, "vecino", "número entero"),
        ]
        for extra, campo, texto in casos:
            with self.subTest(campo=campo, extra=extra):
                datos = self.assertError(self._registrar(**extra), 400, "solicitud_invalida")
                self.assertIn(texto, " ".join(datos["detalles"][campo]))

    def test_sin_permiso_de_editar_ni_eliminar_403(self):
        url = f"{ATENCIONES}{self.a1.pk}/"
        self.assertError(self.client.patch(url, {"estado": "resolved"}, format="json"), 403, "prohibido", "Editar")
        self.assertError(self.client.delete(url), 403, "prohibido", "Eliminar")

    def test_opciones_con_delegacion_fija(self):
        datos = self.client.get(f"{ATENCIONES}opciones/").json()
        self.assertTrue(datos["delegacion_fija"])
        self.assertEqual([d["codigo"] for d in datos["delegaciones"]], ["DEL01"])
        self.assertEqual([t["codigo"] for t in datos["tipos"]], ["TAT01", "TAT03", "TAT07"])
        self.assertEqual([e["codigo"] for e in datos["estados"]], ["received", "in_progress", "resolved"])


class AtencionesDelegadoCoordinadorTests(APITestBase):
    def test_delegado_ve_su_delegacion_y_cambia_el_estado(self):
        self.autenticar(self.delegado)
        numeros = {f["numero"] for f in self.client.get(ATENCIONES).json()["results"]}
        self.assertEqual(numeros, {self.a1.number, self.a2.number})
        url = f"{ATENCIONES}{self.a1.pk}/"
        resp = self.client.patch(url, {"estado": "in_progress"}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["estado_nombre"], "En gestión")
        self.assertNotIn("telefono", resp.json()["vecino"])

    def test_no_se_cambia_vecino_ni_delegacion_y_put_exige_estado(self):
        self.autenticar(self.delegado)
        url = f"{ATENCIONES}{self.a1.pk}/"
        datos = self.assertError(self.client.patch(url, {"vecino": self.luis.pk, "delegacion": self.d2.pk},
                                                   format="json"), 400, "solicitud_invalida")
        self.assertIn("vecino", datos["detalles"])
        self.assertIn("delegacion", datos["detalles"])
        datos = self.assertError(self.client.put(url, {
            "tipo": self.social.pk, "sub_atencion": self.ayuda.pk, "descripcion": "Descripción actualizada.",
        }, format="json"), 400, "solicitud_invalida")
        self.assertEqual(datos["detalles"]["estado"], ["Este campo es requerido."])
        resp = self.client.put(url, {
            "tipo": self.social.pk, "sub_atencion": self.orientacion.pk,
            "descripcion": "Descripción actualizada por el delegado.", "estado": "resolved",
        }, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["sub_atencion"]["codigo"], "SAT02")

    def test_coordinador_elige_delegacion_permitida(self):
        self.autenticar(self.coordinador)
        base = {"vecino": self.maria.pk, "tipo": self.social.pk, "sub_atencion": self.ayuda.pk,
                "descripcion": "Solicitud registrada por el coordinador."}
        self.assertError(self.client.post(ATENCIONES, base, format="json"), 400, "solicitud_invalida", "delegacion")
        self.assertError(self.client.post(ATENCIONES, {**base, "delegacion": self.d3.pk}, format="json"),
                         400, "solicitud_invalida", "No puedes registrar atenciones en esa delegación.")
        resp = self.client.post(ATENCIONES, {**base, "delegacion": self.d2.pk}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.json()["delegacion"]["codigo"], "DEL02")
        opciones = self.client.get(f"{ATENCIONES}opciones/").json()
        self.assertFalse(opciones["delegacion_fija"])
        self.assertEqual(sorted(d["codigo"] for d in opciones["delegaciones"]), ["DEL01", "DEL02"])


class AtencionesAdministradorTests(APITestBase):
    def setUp(self):
        super().setUp()
        self.autenticar(self.admin)

    def test_datos_completos_del_vecino_y_del_responsable(self):
        datos = self.client.get(f"{ATENCIONES}{self.a1.pk}/").json()
        self.assertEqual(datos["vecino"]["rut"], "11.111.111-1")
        self.assertEqual(datos["vecino"]["telefono"], "+56911111111")
        self.assertEqual(datos["vecino"]["correo"], "maria.gonzalez@ejemplo.cl")
        self.assertEqual(datos["responsable"]["correo"], "funcionario@example.test")
        self.assertIn("modificado", datos)

    def test_ve_todas_y_filtra(self):
        self.assertEqual(self.client.get(ATENCIONES).json()["count"], 3)
        self.assertEqual(self.client.get(ATENCIONES, {"estado": "resolved"}).json()["count"], 1)
        self.assertEqual(self.client.get(ATENCIONES, {"delegacion": self.d2.pk}).json()["count"], 1)
        hoy = timezone.localdate().isoformat()
        self.assertEqual(self.client.get(ATENCIONES, {"desde": hoy, "hasta": hoy}).json()["count"], 3)
        self.assertEqual(self.client.get(ATENCIONES, {"search": "certificado"}).json()["count"], 1)
        datos = self.assertError(self.client.get(ATENCIONES, {"delegacion": "abc", "desde": "2026-13-01",
                                                              "estado": "x"}), 400, "solicitud_invalida")
        self.assertEqual(set(datos["detalles"]), {"delegacion", "desde", "estado"})

    def test_eliminar_borrado_logico(self):
        resp = self.client.delete(f"{ATENCIONES}{self.a1.pk}/")
        self.assertEqual(resp.status_code, 200)
        self.a1.refresh_from_db()
        self.assertIsNotNone(self.a1.deleted_at)
        self.assertEqual(self.client.get(ATENCIONES).json()["count"], 2)


class VecinosTests(APITestBase):
    def test_usuario_ve_rut_enmascarado_y_busca_por_rut_completo(self):
        self.autenticar(self.funcionario)
        filas = self.client.get(VECINOS, {"search": "11.111.111-1"}).json()["results"]
        self.assertEqual(filas, [{"id": self.maria.pk, "nombre": "María González Rojas", "rut": "**.***.111-1"}])
        nombres = [f["nombre"] for f in self.client.get(VECINOS).json()["results"]]
        self.assertNotIn("Luis Navarro", nombres)  # inactivo

    def test_administrador_ve_contacto_completo(self):
        self.autenticar(self.admin)
        filas = self.client.get(VECINOS).json()["results"]
        maria = next(f for f in filas if f["id"] == self.maria.pk)
        self.assertEqual(maria["telefono"], "+56911111111")
        self.assertEqual(len(filas), 2)

    def test_solo_lectura_405(self):
        self.autenticar(self.admin)
        self.assertError(self.client.post(VECINOS, {"nombre": "X"}, format="json"), 405, "metodo_no_permitido", "POST")


class EnmascararRutTests(APITestBase):
    def test_formatos(self):
        from api.access import enmascarar_rut

        self.assertEqual(enmascarar_rut("11.111.111-1"), "**.***.111-1")
        self.assertEqual(enmascarar_rut("9.876.543-K"), "*.***.543-K")
        self.assertEqual(enmascarar_rut("12345678"), "*****678")
        self.assertEqual(enmascarar_rut(""), "")
