# API RESTful del SGR (Evaluación Sumativa 4)

La API expone los mantenedores **Delegaciones** y **Tipo de Atención** y la
transacción **Atenciones** para que otras aplicaciones (móviles, servicios
corporativos) intercambien información con el SGR. Está construida con
**Django REST Framework**, se autentica con **JWT (SimpleJWT)** y se documenta
con **Swagger/OpenAPI (drf-spectacular)**.

| Qué | Local | AWS EC2 |
|---|---|---|
| Raíz de la API | http://127.0.0.1:8000/api/v1/ | http://32.199.4.58/api/v1/ |
| Swagger UI (botón **Authorize**) | http://127.0.0.1:8000/api/docs/ | http://32.199.4.58/api/docs/ |
| ReDoc | http://127.0.0.1:8000/api/redoc/ | http://32.199.4.58/api/redoc/ |
| Esquema OpenAPI 3 | http://127.0.0.1:8000/api/schema/ | http://32.199.4.58/api/schema/ |

La aplicación web sigue funcionando igual: la API vive en `/api/` y usa los
mismos modelos, permisos de Django, reglas de negocio y auditoría.

---

## 1. Componentes

| Componente | Dónde |
|---|---|
| Configuración DRF, SimpleJWT y drf-spectacular | `config/settings.py` (`REST_FRAMEWORK`, `SIMPLE_JWT`, `SPECTACULAR_SETTINGS`) |
| Rutas | `config/urls.py` → `api/urls.py` |
| Serializers (uno por perfil) | `api/serializers/catalogos.py`, `api/serializers/atenciones.py`, `api/serializers/auth.py` |
| Endpoints (ViewSets) | `api/views/catalogos.py`, `api/views/atenciones.py`, `api/views/auth.py` |
| Control de acceso por rol | `api/permissions.py` (`ModuloPermiso`) |
| Perfiles y alcance de datos | `api/access.py` |
| Errores JSON | `api/exceptions.py` |
| Bloqueo por intentos y auditoría del login | `api/seguridad.py` |
| Documentación Swagger (ejemplos y errores) | `api/docs.py` |
| Pruebas (64) | `api/tests/` |

Dependencias nuevas (en `requirements.txt`): `djangorestframework`,
`djangorestframework-simplejwt`, `PyJWT`, `drf-spectacular` y
`drf-spectacular-sidecar` (Swagger UI y ReDoc servidos desde el proyecto, sin CDN).

## 2. Autenticación JWT

| Paso | Endpoint | Envía | Recibe |
|---|---|---|---|
| 1. Obtener token | `POST /api/v1/auth/token/` | `username` (o correo) y `password` | `access` (15 min) y `refresh` (24 h), perfil y rol |
| 2. Usar la API | cualquier endpoint | cabecera `Authorization: Bearer <access>` | los datos |
| 3. Renovar | `POST /api/v1/auth/token/refresh/` | `refresh` | nuevo `access` y nuevo `refresh` (el anterior queda revocado) |
| 4. Verificar | `POST /api/v1/auth/token/verify/` | `token` | `{"valido": true}` o 401 |
| 5. Cerrar sesión | `POST /api/v1/auth/logout/` | `refresh` | el refresh pasa a la lista negra |
| Perfil | `GET /api/v1/auth/perfil/` | access | rol, perfil, grupo de Django, permisos y delegaciones |

Ejemplo desde una terminal Linux o macOS (en la EC2 funciona igual):

```bash
curl -s -X POST http://32.199.4.58/api/v1/auth/token/ -H "Content-Type: application/json" -d '{"username": "superadmin", "password": "Demo2026!"}'
```

```bash
curl -s http://32.199.4.58/api/v1/delegaciones/ -H "Authorization: Bearer PEGA_AQUI_EL_ACCESS"
```

Desde PowerShell (Windows):

```powershell
$t = Invoke-RestMethod -Method Post -Uri http://32.199.4.58/api/v1/auth/token/ -ContentType 'application/json' -Body '{"username": "superadmin", "password": "Demo2026!"}'
Invoke-RestMethod -Uri http://32.199.4.58/api/v1/delegaciones/ -Headers @{ Authorization = "Bearer $($t.access)" } | ConvertTo-Json -Depth 5
```

Configuración (`SIMPLE_JWT` en `config/settings.py`):

- Access de **15 minutos** y refresh de **24 horas** (`JWT_ACCESS_MINUTES`, `JWT_REFRESH_HOURS`).
- **Rotación** del refresh con **lista negra** (`rest_framework_simplejwt.token_blacklist`).
- Firma **HS256** con una clave propia `JWT_SIGNING_KEY` (en el `.env`, distinta de
  `DJANGO_SECRET_KEY`) y emisor `iss = sgr-laserena`, que se valida en cada token.
- El payload solo lleva `user_id`, `perfil` y `rol`: **ningún dato sensible**.
- Solo cuentas **activas** y con un **rol activo** reciben token.
- **Bloqueo**: 5 intentos fallidos bloquean la cuenta 10 minutos, con el mismo
  contador del login web. Además, como máximo **10 solicitudes por minuto** al endpoint de tokens.
- Cada inicio de sesión por la API (correcto, fallido o bloqueado) queda en la auditoría.

## 3. Endpoints

Todos devuelven JSON. Los listados son paginados (`count`, `next`, `previous`,
`results`; 20 por página, `page_size` hasta 100) y aceptan `search` (sin tildes
ni mayúsculas, como la web) y `ordering` (con `-` para descendente).

| Método | Ruta | Qué hace | Permiso de Django |
|---|---|---|---|
| GET | `/api/v1/delegaciones/` | Listar (filtro `estado`) | `delegations.view` |
| POST | `/api/v1/delegaciones/` | Crear | `delegations.create` |
| GET | `/api/v1/delegaciones/{id}/` | Consultar | `delegations.view` |
| PUT / PATCH | `/api/v1/delegaciones/{id}/` | Modificar (todo / parcial) | `delegations.edit` |
| DELETE | `/api/v1/delegaciones/{id}/` | Eliminar (borrado lógico; 409 si tiene datos asociados) | `delegations.delete` |
| GET, POST | `/api/v1/tipos-atencion/` | Listar (con sus sub atenciones) / crear | `attention_types.view` / `.create` |
| GET, PUT, PATCH, DELETE | `/api/v1/tipos-atencion/{id}/` | Consultar / modificar / eliminar (409 si tiene sub atenciones) | `attention_types.*` |
| GET | `/api/v1/atenciones/` | Listar las atenciones del alcance del rol (filtros `estado`, `delegacion`, `tipo`, `desde`, `hasta`) | `attentions.view` |
| POST | `/api/v1/atenciones/` | Registrar una atención | `attentions.create` |
| GET | `/api/v1/atenciones/{id}/` | Consultar | `attentions.view` |
| PUT / PATCH | `/api/v1/atenciones/{id}/` | Modificar tipo, sub atención, descripción y estado | `attentions.edit` |
| DELETE | `/api/v1/atenciones/{id}/` | Eliminar (borrado lógico) | `attentions.delete` |
| GET | `/api/v1/atenciones/opciones/` | Delegaciones, tipos y estados para registrar | un permiso de Atenciones |
| GET | `/api/v1/vecinos/` y `/{id}/` | Buscar el vecino para registrar (solo lectura) | `attentions.view` o `.create` |

La **transacción Atenciones** relaciona los dos mantenedores (Delegación y Tipo
y Sub atención) con el Vecino y el Funcionario responsable. Reglas (las mismas
del formulario web): número `ATN-0000`, fecha, responsable y estado «Ingresada»
automáticos; Delegado y Funcionario registran en su delegación; tipo y sub
atención activos y relacionados; descripción de 10 a 500 caracteres; al
modificar no se cambian el vecino ni la delegación.

Ejemplo para registrar una atención:

```json
{
  "vecino": 1,
  "tipo": 1,
  "sub_atencion": 1,
  "descripcion": "Vecina solicita ayuda social para su grupo familiar."
}
```

## 4. Control de acceso basado en roles

Cada verbo HTTP exige un permiso de la matriz del rol: GET → `view`,
POST → `create`, PUT/PATCH → `edit`, DELETE → `delete`. Son los mismos
permisos de Django (`sgr_core.<acción>_<módulo>`) que usa la web: si se
modifica la matriz en **Roles**, la API aplica el cambio de inmediato.

| Rol (grupo de Django) | Perfil de la API | Delegaciones | Tipo de Atención | Atenciones |
|---|---|---|---|---|
| ROL01 Superadministrador | Administrador | GET, POST, PUT, PATCH, DELETE | GET, POST, PUT, PATCH, DELETE | Todas: GET, POST, PUT, PATCH, DELETE |
| ROL02 Coordinador | Usuario | 403 | GET, POST, PUT, PATCH | Sus delegaciones autorizadas: GET, POST, PUT, PATCH |
| ROL03 Delegado municipal | Usuario | 403 | 403 | Su delegación: GET, POST, PUT, PATCH |
| ROL04 Funcionario | Usuario | 403 | 403 | Solo las que registró: GET, POST |

- Sin permiso → **403** con un mensaje claro, y el intento queda en la auditoría.
- Un registro fuera del alcance responde **404** (no se revela que existe).
- Sin token o con token vencido → **401**.

## 5. Protección de datos sensibles

Serializers diferenciados por perfil, siempre con **lista explícita de campos**
(nunca `__all__`):

| Dato | Perfil Administrador | Perfil Usuario |
|---|---|---|
| Delegación | Todos los campos + descripción, color, totales y fechas de auditoría | Código, nombre, comuna, dirección y estado |
| Tipo de atención | Todos los campos + total de atenciones y fechas | Código, nombre, descripción, estado y sub atenciones |
| Vecino de una atención | RUT completo, nombre, **teléfono**, **correo** y estado | Nombre y **RUT enmascarado** (`**.***.111-1`) |
| Responsable de una atención | Id, usuario, nombre y **correo** | Solo el nombre |
| Evidencias | URL de la imagen y del documento | Solo si existen (sí/no) |
| Perfil propio | Incluye el correo | Sin correo |
| Contraseñas | Nunca se envían (no hay campo de contraseña en ninguna respuesta) | Nunca |

## 6. Respuestas JSON y errores

Toda respuesta es JSON. Los errores siempre tienen la misma forma:

```json
{
  "estado": 400,
  "error": "solicitud_invalida",
  "mensaje": "Los datos enviados no son válidos. Revisa el detalle de cada campo.",
  "detalles": {"codigo": ["Ya existe una delegación con este código."]}
}
```

| Código | Cuándo |
|---|---|
| 200 OK | Consulta, modificación, eliminación (con mensaje) |
| 201 Created | Registro creado (con cabecera `Location` en Atenciones) |
| 400 Bad Request | Datos inválidos, JSON mal formado, filtros mal escritos |
| 401 Unauthorized | Sin token, token inválido o vencido, credenciales incorrectas |
| 403 Forbidden | El rol no tiene el permiso, o la cuenta no tiene un rol activo |
| 404 Not Found | No existe, está fuera del alcance o la ruta no existe |
| 405 Method Not Allowed | Por ejemplo POST en `/vecinos/` (solo lectura) |
| 409 Conflict | Eliminar un registro con datos asociados |
| 415 Unsupported Media Type | El cuerpo no viene en JSON |
| 429 Too Many Requests | Límite de solicitudes o cuenta bloqueada por intentos |
| 500 Internal Server Error | Error inesperado: mensaje genérico, sin detalles internos (la traza queda en el log) |

## 7. Recomendaciones de seguridad (obtenidas con IA) y cómo se aplicaron

| Recomendación | Aplicación |
|---|---|
| Access token de vida corta y refresh revocable | 15 min / 24 h, rotación + lista negra, cierre de sesión |
| Clave de firma propia y emisor validado | `JWT_SIGNING_KEY` en el `.env`; `iss = sgr-laserena` |
| No guardar datos sensibles en el JWT | Payload con `user_id`, `perfil` y `rol` |
| Solo JWT en la API (sin cookies) | Evita CSRF; cabecera `Authorization: Bearer` |
| Proteger el login contra fuerza bruta | 10 solicitudes/min + bloqueo de 5 intentos compartido con la web |
| Mínimo privilegio y validación en el servidor | `ModuloPermiso` con `user.has_perm` en cada endpoint; sin rol activo no hay token |
| Evitar IDOR (acceso a registros ajenos) | Alcance por rol en la consulta; fuera de alcance → 404 + auditoría |
| No exponer campos por accidente | Serializers con lista explícita y diferenciados por perfil; RUT enmascarado |
| Validar toda entrada | Tipos, largos, estados y reglas de negocio iguales a la web; campos de solo lectura |
| Manejo seguro de errores | Formato JSON único; 500 genérico sin trazas |
| Limitar la exposición masiva | Solo JSON, paginación con máximo 100, límite de solicitudes por usuario |
| Trazabilidad | Cada escritura y cada acceso denegado por la API queda en la auditoría |
| Cadena de suministro | Swagger UI sin CDN (drf-spectacular-sidecar) y dependencias con versión fija |
| Cifrado en tránsito | Recomendado HTTPS: la EC2 de AWS Academy no tiene dominio ni certificado, por eso el token viaja por HTTP; en producción se debe agregar TLS |

## 8. Probar con Swagger

1. Abre `/api/docs/`.
2. En **Autenticación → POST /api/v1/auth/token/** → *Try it out* → elige el ejemplo
   «Administrador» → *Execute*. Copia el valor de `access`.
3. Presiona **Authorize** (arriba a la derecha), pega el token y presiona *Authorize* → *Close*.
4. Ejecuta cualquier endpoint (*Try it out* → *Execute*). El candado cerrado indica
   que la petición lleva el token.
5. Para ver el perfil Usuario repite el paso 2 con `funcionario` y vuelve a autorizar.

## 9. Pruebas automatizadas

```bash
python manage.py test api
```

64 pruebas de la API: tokens, refresh con rotación, lista negra, bloqueo y límite
de solicitudes, 401/403/404/405/409/415/429/500 en JSON, permisos por rol, campos
por perfil, reglas de la transacción, filtros, Swagger sin CDN y esquema OpenAPI
válido. La suite completa del proyecto tiene 356 pruebas (SQLite y MariaDB).
