"""Datos comunes de las pruebas de la API (Evaluación 4)."""
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from operaciones.models import Attention, Neighbor
from portal.tests.helpers import (
    DEMO_PASSWORD,
    TEST_STORAGES,
    ensure_roles,
    make_delegation,
    make_employee,
    make_user,
)
from sgr_core.models import AttentionSubtype, AttentionType


@override_settings(STORAGES=TEST_STORAGES)
class APITestBase(APITestCase):
    """Roles, delegaciones, usuarios, catálogos, vecinos y atenciones de prueba."""

    @classmethod
    def setUpTestData(cls):
        cls.roles = ensure_roles()
        cls.d1 = make_delegation("Centro", "DEL01", color="#C62828")
        cls.d2 = make_delegation("Avenida del Mar", "DEL02", color="#1D6FA5")
        cls.d3 = make_delegation("La Pampa", "DEL05")
        cls.d4 = make_delegation("Las Compañías", "DEL04")

        cls.admin = make_employee(
            "admin", "10.000.000-1", cls.d1, cls.roles["ROL01"], email="admin@example.test",
            first_name="Ana", last_name="Admin",
        )
        cls.coordinador = make_employee("coordinador", "10.000.000-2", cls.d1, cls.roles["ROL02"],
                                        email="coordinador@example.test")
        cls.coordinador.authorized_delegations.set([cls.d1, cls.d2])
        cls.delegado = make_employee("delegado", "10.000.000-3", cls.d1, cls.roles["ROL03"],
                                     email="delegado@example.test")
        cls.funcionario = make_employee(
            "funcionario", "10.000.000-4", cls.d1, cls.roles["ROL04"], email="funcionario@example.test",
            first_name="Funcionario", last_name="Centro",
        )
        cls.funcionario2 = make_employee("funcionario2", "10.000.000-5", cls.d1, cls.roles["ROL04"])
        cls.funcionario_mar = make_employee("funcionario.mar", "10.000.000-6", cls.d2, cls.roles["ROL04"])
        cls.sin_rol = make_user("sinrol", email="sinrol@example.test")
        cls.inactivo = make_employee("inactivo", "10.000.000-7", cls.d1, cls.roles["ROL04"], is_active=False)

        cls.social = AttentionType.objects.create(code="TAT01", name="Social")
        cls.ayuda = AttentionSubtype.objects.create(code="SAT01", name="Ayuda social", attention_type=cls.social)
        cls.orientacion = AttentionSubtype.objects.create(
            code="SAT02", name="Orientación social", attention_type=cls.social,
        )
        cls.administrativa = AttentionType.objects.create(code="TAT03", name="Administrativa")
        cls.certificado = AttentionSubtype.objects.create(
            code="SAT05", name="Certificado de residencia", attention_type=cls.administrativa,
        )
        cls.tipo_inactivo = AttentionType.objects.create(code="TAT09", name="Antiguo", status="Inactivo")
        cls.sub_inactiva = AttentionSubtype.objects.create(
            code="SAT09", name="Sub antigua", attention_type=cls.tipo_inactivo,
        )
        cls.tipo_libre = AttentionType.objects.create(code="TAT07", name="Sin uso")

        cls.maria = Neighbor.objects.create(
            identifier="11.111.111-1", full_name="María González Rojas", phone="+56911111111",
            email="maria.gonzalez@ejemplo.cl",
        )
        cls.luis = Neighbor.objects.create(
            identifier="15.151.515-5", full_name="Luis Navarro", phone="+56915151515", status="Inactivo",
        )

        cls.a1 = cls._atencion(cls.funcionario, cls.d1, "Vecina solicita ayuda social para su familia.")
        cls.a2 = cls._atencion(cls.funcionario2, cls.d1, "Solicita orientación sobre beneficios.")
        cls.a3 = cls._atencion(cls.funcionario_mar, cls.d2, "Solicita certificado de residencia.",
                               tipo=cls.administrativa, sub=cls.certificado, estado="resolved")

    @classmethod
    def _atencion(cls, empleado, delegacion, texto, tipo=None, sub=None, estado="received"):
        atencion = Attention(
            neighbor=cls.maria, delegation=delegacion, attention_type=tipo or cls.social,
            attention_subtype=sub or cls.ayuda, description=texto, responsible=empleado.user, status=estado,
        )
        atencion.save()
        return atencion

    def setUp(self):
        cache.clear()  # contadores de bloqueo y límites de solicitudes en cero

    def autenticar(self, usuario):
        """Cabecera Authorization: Bearer con un access token del usuario."""
        user = getattr(usuario, "user", usuario)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")

    def sin_token(self):
        self.client.credentials()

    def assertError(self, resp, estado, error, contiene=None):
        """Respuesta de error con el formato estándar de la API."""
        self.assertEqual(resp.status_code, estado, resp.content)
        self.assertEqual(resp["Content-Type"], "application/json; charset=utf-8")
        datos = resp.json()
        self.assertEqual(datos["estado"], estado)
        self.assertEqual(datos["error"], error)
        self.assertTrue(datos["mensaje"])
        if contiene:
            self.assertIn(contiene, str(datos))
        return datos


__all__ = ["APITestBase", "DEMO_PASSWORD"]
