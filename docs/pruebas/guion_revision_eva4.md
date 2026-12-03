# Guion de pruebas para la revisión presencial (Evaluación Sumativa 4: API RESTful)

Ordenado según los 10 criterios de la escala de apreciación (10 puntos cada uno).
Cada prueba dice **qué hacer**, **qué debe pasar** y **qué explicar**. La guía
técnica completa está en [`docs/api_rest.md`](../api_rest.md).

Usuarios demo (clave **`Demo2026!`**, se puede entrar con usuario o correo):

| Usuario | Rol | Perfil de la API |
|---|---|---|
| `superadmin` | Superadministrador | **Administrador**: todos los campos y todas las operaciones |
| `coordinador` | Coordinador | **Usuario**: Tipo de Atención (sin eliminar) y Atenciones de sus delegaciones |
| `delegado` | Delegado municipal | **Usuario**: Atenciones de su delegación |
| `funcionario` | Funcionario | **Usuario**: solo registra y ve sus atenciones |
| `delegado.mar` | Delegado | Úsalo para mostrar el bloqueo por intentos |

En la EC2 la dirección es `http://32.199.4.58` (IP elástica).

---

## Antes de que llegue el profesor (checklist)

- [ ] Learner Lab iniciado e instancia **En ejecución** (2/2 comprobaciones).
- [ ] Solo la primera vez después de subir la Evaluación 4, en la EC2:
      `cd ~/sgr-laserena-backend && git pull origin main && bash deploy/instalar_ec2.sh`
      (responde `no` a los datos demo). Instala DRF/JWT/Swagger, migra, ejecuta
      collectstatic, crea `JWT_SIGNING_KEY` y reinicia el servicio.
- [ ] `venv/bin/python manage.py verificar_despliegue` termina con "Todo listo para la revisión"
      y la sección **API RESTful** sale toda en ✓.
- [ ] Abiertos en el navegador: `http://32.199.4.58/api/docs/` (Swagger),
      `http://32.199.4.58/` (la web), phpMyAdmin y GitHub.
- [ ] VS Code con el proyecto abierto en `config/settings.py` y la carpeta `api/`.

---

## 1. Configura correctamente Django REST Framework

1. Muestra en `config/settings.py`: `INSTALLED_APPS` (`rest_framework`,
   `rest_framework_simplejwt.token_blacklist`, `drf_spectacular`, `api`) y el bloque
   `REST_FRAMEWORK` (JWT, `IsAuthenticated` + `ModuloPermiso`, solo JSON, paginación,
   manejador de errores, límites de solicitudes).
2. Muestra los serializers (`api/serializers/`), los ViewSets (`api/views/`) y las rutas
   (`api/urls.py` con `SimpleRouter`).
3. Abre `http://32.199.4.58/api/v1/` → JSON con los enlaces a la documentación y los recursos.

**Qué explicar:** DRF se instaló con `pip` (versión fija en `requirements.txt`); cada recurso
tiene un serializer por perfil y un ViewSet; el router genera las rutas REST
(`/delegaciones/` y `/delegaciones/{id}/`).

## 2. Endpoints RESTful para los mantenedores y la transacción

En Swagger, autorizado como `superadmin` (ver el punto 3):

| # | Endpoint | Datos | Debe pasar |
|---|---|---|---|
| 2.1 | `GET /api/v1/delegaciones/` | — | 200, lista paginada (`count`, `results`) |
| 2.2 | `POST /api/v1/delegaciones/` | `{"codigo": "DEL10", "nombre": "Delegación API", "comuna": "La Serena"}` | **201 Created** con el registro |
| 2.3 | `PUT /api/v1/delegaciones/{id}/` | todos los campos con otro nombre | 200 |
| 2.4 | `PATCH /api/v1/delegaciones/{id}/` | `{"estado": "Inactiva"}` | 200, solo cambia el estado |
| 2.5 | `DELETE /api/v1/delegaciones/{id}/` | id de DEL10 | 200, "registro eliminado (borrado lógico…)" |
| 2.6 | `DELETE /api/v1/delegaciones/{id}/` | id de Centro (DEL01) | **409**: tiene usuarios y atenciones |
| 2.7 | `POST /api/v1/tipos-atencion/` | `{"codigo": "TAT11", "nombre": "Medioambiente"}` | 201, y GET/PUT/PATCH/DELETE igual que arriba |
| 2.8 | `GET /api/v1/atenciones/opciones/` | — | delegaciones, tipos con sub atenciones y estados |
| 2.9 | `POST /api/v1/atenciones/` | `{"vecino": 1, "delegacion": 2, "tipo": 1, "sub_atencion": 1, "descripcion": "Registrada desde la API en la revisión."}` (usa los id que muestran `/opciones/` y `/vecinos/`) | 201, número `ATN-00xx` |
| 2.10 | `PATCH /api/v1/atenciones/{id}/` | `{"estado": "in_progress"}` | 200, estado "En gestión" |
| 2.11 | `DELETE /api/v1/atenciones/{id}/` | — | 200, borrado lógico |

**Qué explicar:** recursos en plural, verbos HTTP para cada operación, códigos de estado
estándar y borrado lógico (en phpMyAdmin la fila queda con `deleted_at`). La transacción
Atenciones relaciona Delegación, Tipo/Sub atención, Vecino y Funcionario responsable, con
las mismas validaciones que el formulario web.

## 3. Autenticación JWT

1. Sin autorizar, ejecuta `GET /api/v1/atenciones/` → **401** "Debes autenticarte…".
2. `POST /api/v1/auth/token/` con el ejemplo **Administrador** → `access`, `refresh`,
   `expira_en: 900`, perfil y rol.
3. **Authorize** → pega el `access` → *Authorize* → *Close*. Repite el paso 1 → **200**.
4. `POST /api/v1/auth/token/refresh/` con el `refresh` → nuevo par. Vuelve a enviar el
   refresh anterior → **401** (quedó en la lista negra por la rotación).
5. `POST /api/v1/auth/token/verify/` con el access → `{"valido": true}`.
6. `POST /api/v1/auth/logout/` con el refresh → "token de renovación revocado".

**Qué explicar:** el access dura 15 minutos y se envía en la cabecera
`Authorization: Bearer …` (se ve en el *curl* que muestra Swagger); el refresh dura 24 horas y
rota; la firma es HS256 con `JWT_SIGNING_KEY` del `.env`; el token valida emisor y vencimiento.

## 4. Respuestas JSON válidas y estructuradas

Muestra estos casos y que todos tienen `estado`, `error`, `mensaje` (y `detalles` en las
validaciones):

| Caso | Código |
|---|---|
| `POST /delegaciones/` con `{"codigo": "DEL01", "nombre": "Centro", "color": "rojo"}` | 400 con el error de cada campo |
| Sin token | 401 |
| `funcionario` en `GET /delegaciones/` | 403 |
| `GET /delegaciones/9999/` y `http://32.199.4.58/api/v1/no-existe/` | 404 en JSON |
| `POST /vecinos/` | 405 |
| `DELETE` de Centro | 409 |

**Qué explicar:** el manejador `api/exceptions.py` da el mismo formato a todos los errores;
un error inesperado responde 500 genérico y la traza queda solo en el log del servidor.

## 5. Control de acceso basado en roles

1. Autorizado como `funcionario`: `GET /delegaciones/` y `GET /tipos-atencion/` → **403**;
   `GET /atenciones/` → solo las que él registró.
2. Como `funcionario`: `PATCH /atenciones/{id}/` → **403** (no tiene permiso de editar).
3. Como `coordinador`: `POST /tipos-atencion/` → 201, pero `DELETE` → **403**.
4. Como `funcionario`: `GET /atenciones/{id}/` de una atención de otro → **404** (no revela que existe).
5. En la web, como `superadmin`: Roles → Coordinador → desmarca "Tipo de Atención: Crear" →
   Guardar. En Swagger, el `POST /tipos-atencion/` del coordinador ahora da 403. Vuelve a marcarlo.

**Qué explicar:** `api/permissions.py` traduce GET/POST/PUT-PATCH/DELETE a ver/crear/editar/
eliminar y consulta `user.has_perm` con los mismos permisos y grupos de Django de la web.

## 6. Protección de la información sensible

1. Como `superadmin`: `GET /atenciones/{id}/` (por ejemplo id 1) → el vecino trae RUT completo, **teléfono** y
   **correo**, y el responsable su correo.
2. Como `funcionario`: la misma atención (o una suya) → vecino con **RUT enmascarado**
   `**.***.111-1`, sin teléfono ni correo; responsable solo con el nombre.
3. `GET /vecinos/?search=11.111.111-1` como funcionario → lo encuentra, pero solo ve nombre
   y RUT enmascarado.
4. `GET /auth/perfil/`: el administrador ve su correo; el funcionario no.

**Qué explicar:** serializers diferenciados por perfil (`api/serializers/atenciones.py`), con
lista explícita de campos; las contraseñas nunca se serializan y el JWT no lleva datos sensibles.

## 7. Swagger/OpenAPI funcional

1. `http://32.199.4.58/api/docs/`: endpoints agrupados (Autenticación, Delegaciones, Tipos de
   atención, Atenciones, Vecinos), con descripción, parámetros, respuestas posibles y ejemplos.
2. Abre un endpoint → **Examples** (ejemplos de petición y de respuesta por perfil) y **Schema**.
3. Muestra **Authorize** y ejecuta con *Try it out*.
4. Muestra `http://32.199.4.58/api/redoc/` y `http://32.199.4.58/api/schema/` (OpenAPI 3).

**Qué explicar:** drf-spectacular genera el esquema desde el código; Swagger UI se sirve desde
el propio proyecto (sin CDN); `persistAuthorization` mantiene el token al recargar.

## 8. Recomendaciones de seguridad obtenidas con IA

Muestra la tabla de la sección 7 de `docs/api_rest.md` y dos demostraciones:

1. Con `delegado.mar`, pide 5 tokens con clave incorrecta → el 5.º responde **429** "límite de
   intentos" y ya no entrega token ni con la clave correcta (el bloqueo es el mismo de la web).
2. Pide más de 10 tokens en un minuto → **429** con "Intenta nuevamente en N segundos".

**Qué explicar:** tokens cortos con rotación y lista negra, clave de firma propia, mínimo
privilegio, alcance por rol contra IDOR, validación de entradas, errores sin detalles internos,
límites de solicitudes, auditoría y dependencias sin CDN. Pendiente para producción: HTTPS.

## 9. Despliegue en AWS EC2

1. Consola de AWS → EC2 → instancia **En ejecución** con la IP elástica `32.199.4.58`.
2. **Conectar** (EC2 Instance Connect) → terminal.
3. `cd ~/sgr-laserena-backend && source venv/bin/activate && pip list | grep -i -E "django|jwt|spectacular"`
   (entorno virtual con las dependencias).
4. `sudo systemctl status sgr` → **active (running)**.
5. `python manage.py showmigrations token_blacklist` (todas con [X]) y `python manage.py verificar_despliegue`.
6. Desde la misma terminal:
   `curl -s -X POST http://127.0.0.1:8000/api/v1/auth/token/ -H "Content-Type: application/json" -d '{"username": "superadmin", "password": "Demo2026!"}'`
7. Desde tu PC: Swagger y la web en `http://32.199.4.58/` (grupo de seguridad con HTTP 80 abierto).

**Qué explicar:** Nginx (puerto 80) → Gunicorn (servicio `sgr`) → Django (web + API) → MariaDB;
el `.env` guarda las claves (incluida `JWT_SIGNING_KEY`) y nunca se sube a GitHub.

## 10. Documentación y demostración técnica

- Informe técnico (Word/PDF): arquitectura, DRF, seguridad, Swagger, AWS, IA y conclusiones.
- `docs/api_rest.md`, este guion y el README actualizados en GitHub.
- GitHub: historial de commits de la Evaluación 4 (uno por etapa).
- Pruebas: `python manage.py test api` (64) y la suite completa (356).

---

## Preguntas probables (respuestas cortas)

1. **¿Qué es un serializer?** Convierte modelos a JSON y valida el JSON que llega antes de guardar.
2. **¿Diferencia entre access y refresh?** El access autoriza cada petición y dura 15 minutos;
   el refresh solo sirve para pedir un access nuevo y dura 24 horas.
3. **¿Qué pasa si roban un access token?** Sirve como máximo 15 minutos. El refresh se puede
   revocar con `logout` y se rota en cada uso.
4. **¿Por qué 401 y no 403 sin token?** 401 = no sé quién eres; 403 = sé quién eres pero tu rol
   no tiene permiso.
5. **¿Cómo decide la API qué campos mostrar?** Por el perfil del rol: Superadministrador →
   serializer de administrador; el resto → serializer público.
6. **¿Por qué 404 para una atención ajena?** Para no confirmar que existe (evita enumerar
   registros); igual queda en la auditoría.
7. **¿Dónde se configura JWT?** `SIMPLE_JWT` en `config/settings.py`, con valores del `.env`.
8. **¿Por qué PUT y PATCH?** PUT reemplaza todos los campos editables; PATCH solo los enviados.
9. **¿La API y la web comparten la base y los permisos?** Sí: mismos modelos, grupos, permisos,
   validaciones y auditoría; la API solo es otra forma de acceso.

## Si algo falla durante la revisión

| Problema | Qué hacer |
|---|---|
| 401 en todo | El access venció (15 min): pide otro token y vuelve a presionar Authorize |
| 429 al pedir token | Espera 1 minuto (límite) o 10 minutos (bloqueo por intentos), o `sudo systemctl restart sgr` |
| Swagger sin estilos | `venv/bin/python manage.py collectstatic --noinput && sudo systemctl restart sgr` |
| 502 Bad Gateway | `sudo systemctl restart sgr` y `sudo journalctl -u sgr -n 50 --no-pager` |
| `No module named rest_framework` | `venv/bin/pip install -r requirements.txt && sudo systemctl restart sgr` |
