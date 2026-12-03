import os
import sys
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(os.path.join(BASE_DIR, '.env'))

SECRET_KEY = os.getenv('DJANGO_SECRET_KEY', 'django-insecure-municipalidad-laserena-sgr-2026-key')

# Los tests usan un hasher de contraseñas rápido: el PBKDF2 por defecto hace que
# la suite (que crea decenas de usuarios demo) tarde minutos. En producción y
# desarrollo se conserva el hasher seguro por defecto.
if 'test' in sys.argv:
    PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

DEBUG = os.getenv('DEBUG', 'True') == 'True'

ALLOWED_HOSTS = [host.strip() for host in os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')]

INSTALLED_APPS = [
    # Sin 'django.contrib.admin' (Evaluación 3): toda la gestión es por el portal.
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Aplicaciones del dominio SGR
    'sgr_core.apps.SgrCoreConfig',
    'operaciones.apps.OperacionesConfig',
    'portal.apps.PortalConfig',
    'anymail',
    # API RESTful (Evaluación 4): Django REST Framework, JWT y Swagger/OpenAPI.
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'drf_spectacular',
    'drf_spectacular_sidecar',
    'api.apps.ApiConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'portal.context_processors.sgr_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# Base de datos configurable vía variables de entorno (.env).
# Por defecto SQLite; para otro motor basta con definir DB_ENGINE y sus parámetros.
DB_ENGINE = os.getenv('DB_ENGINE', 'django.db.backends.sqlite3')

if DB_ENGINE == 'django.db.backends.sqlite3':
    _db_name = Path(os.getenv('DB_NAME') or 'db.sqlite3')
    DATABASES = {
        'default': {
            'ENGINE': DB_ENGINE,
            'NAME': _db_name if _db_name.is_absolute() else BASE_DIR / _db_name,
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': DB_ENGINE,
            'NAME': os.getenv('DB_NAME', ''),
            'USER': os.getenv('DB_USER', ''),
            'PASSWORD': os.getenv('DB_PASSWORD', ''),
            'HOST': os.getenv('DB_HOST', ''),
            'PORT': os.getenv('DB_PORT', ''),
            # Conjunto de caracteres completo (tildes, eñes, emojis) en MariaDB/MySQL.
            'OPTIONS': {'charset': 'utf8mb4'},
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'es-cl'
TIME_ZONE = 'America/Santiago'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = []

# Archivos subidos por los usuarios (imagenes y documentos de las atenciones).
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# --- Email ---------------------------------------------------------------
EMAIL_BACKEND = os.getenv('EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend')
EMAIL_HOST = os.getenv('EMAIL_HOST', '')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'True') == 'True'
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'no-reply@sgr.municipalidadla-serena.cl')

# Mailtrap Sending API (requiere django-anymail). El token se lee desde el .env
# local; nunca se hardcodea ni se sube a GitHub. Si EMAIL_BACKEND es
# anymail.backends.mailtrap.EmailBackend y no hay token, Anymail fallará al
# intentar enviar (el error queda en el log del servidor).
ANYMAIL = {
    'MAILTRAP_API_TOKEN': os.getenv('MAILTRAP_API_TOKEN', ''),
}

# --- Autenticación --------------------------------------------------------
AUTHENTICATION_BACKENDS = [
    'portal.backends.EmailOrUsernameBackend',
    'django.contrib.auth.backends.ModelBackend',
]

# Recuperación de contraseña por enlace (Evaluación 3): vigencia del token en
# SEGUNDOS (por defecto 30 minutos). El token lo genera
# django.contrib.auth.tokens.default_token_generator.
PASSWORD_RESET_TIMEOUT = int(os.getenv('PASSWORD_RESET_TIMEOUT', '1800'))
# URL pública del sitio para armar el enlace del correo (opcional). Si se deja
# vacía se usa el host de la petición (por ejemplo la IP pública de la EC2).
SITE_URL = os.getenv('SITE_URL', '')

# --- Seguridad (cabeceras y cookies) -------------------------------------
# X-Frame-Options lo envía XFrameOptionsMiddleware (DENY por defecto).
# X-Content-Type-Options: nosniff.
SECURE_CONTENT_TYPE_NOSNIFF = True
# La cookie de sesión no debe ser legible por JavaScript.
SESSION_COOKIE_HTTPONLY = True
# El servidor de pruebas/despliegue actual sirve por HTTP: no se activan
# SESSION_COOKIE_SECURE ni SECURE_SSL_REDIRECT. Actívalos solo al pasar a HTTPS.

# --- Rutas de autenticación -----------------------------------------------
LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'dashboard'
LOGOUT_REDIRECT_URL = 'login'

# --- API RESTful (Evaluación 4) -------------------------------------------
# Django REST Framework: la API solo acepta y responde JSON, se autentica
# únicamente con JWT (sin sesión ni cookies, así no depende de CSRF) y cada
# endpoint exige además el permiso de Django del rol (api/permissions.py).
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
        'api.permissions.ModuloPermiso',
    ),
    'DEFAULT_RENDERER_CLASSES': ('rest_framework.renderers.JSONRenderer',),
    'DEFAULT_PARSER_CLASSES': ('rest_framework.parsers.JSONParser',),
    'DEFAULT_PAGINATION_CLASS': 'api.pagination.Paginacion',
    'PAGE_SIZE': 20,
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'EXCEPTION_HANDLER': 'api.exceptions.manejar_excepcion',
    'NON_FIELD_ERRORS_KEY': 'general',
    # Límite de solicitudes (protección contra fuerza bruta y abuso).
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'anon': os.getenv('API_THROTTLE_ANON', '60/minute'),
        'user': os.getenv('API_THROTTLE_USER', '300/minute'),
        'auth': os.getenv('API_THROTTLE_AUTH', '10/minute'),
    },
    # Detrás de Nginx la IP real del cliente viene en X-Forwarded-For.
    'NUM_PROXIES': int(os.getenv('API_NUM_PROXIES', '1')),
}

# SimpleJWT: access token corto, refresh con rotación y lista negra (al
# renovar o cerrar sesión el refresh anterior queda revocado) y una clave de
# firma propia que se lee del .env (si falta, se usa SECRET_KEY).
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=int(os.getenv('JWT_ACCESS_MINUTES', '15'))),
    'REFRESH_TOKEN_LIFETIME': timedelta(hours=int(os.getenv('JWT_REFRESH_HOURS', '24'))),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': os.getenv('JWT_SIGNING_KEY') or SECRET_KEY,
    'ISSUER': 'sgr-laserena',
    'AUTH_HEADER_TYPES': ('Bearer',),
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
    'TOKEN_OBTAIN_SERIALIZER': 'api.serializers.auth.TokenSerializer',
}

# Swagger/OpenAPI con drf-spectacular. Swagger UI y ReDoc se sirven desde el
# propio proyecto (drf-spectacular-sidecar): no dependen de un CDN.
SPECTACULAR_SETTINGS = {
    'TITLE': 'API SGR · Municipalidad de La Serena',
    'DESCRIPTION': (
        'API RESTful del Sistema de Gestión de Resultados (SGR). Expone los mantenedores '
        '**Delegaciones** y **Tipo de Atención** y la transacción **Atenciones**.\n\n'
        '**Cómo usarla:** obtén un token en `POST /api/v1/auth/token/`, presiona **Authorize** '
        'y pega el `access`. El token dura 15 minutos; renuévalo con `POST /api/v1/auth/token/refresh/`.\n\n'
        '**Perfiles:** el *Administrador* (Superadministrador) ve todos los campos. El perfil '
        '*Usuario* (Coordinador, Delegado y Funcionario) ve solo campos públicos: sin correos, '
        'teléfonos ni RUT completos. Cada operación exige además el permiso del rol.\n\n'
        '**Errores:** siempre en JSON con `estado`, `error`, `mensaje` y, si corresponde, `detalles`.'
    ),
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'SCHEMA_PATH_PREFIX': r'/api/v1',
    'COMPONENT_SPLIT_REQUEST': True,
    'SWAGGER_UI_DIST': 'SIDECAR',
    'SWAGGER_UI_FAVICON_HREF': 'SIDECAR',
    'REDOC_DIST': 'SIDECAR',
    'SWAGGER_UI_SETTINGS': {
        'persistAuthorization': True,
        'displayRequestDuration': True,
        'filter': True,
        'docExpansion': 'list',
    },
    'TAGS': [
        {'name': 'Autenticación', 'description': 'Tokens JWT (access y refresh), cierre de sesión y perfil.'},
        {'name': 'Delegaciones', 'description': 'Mantenedor 1: delegaciones municipales.'},
        {'name': 'Tipos de atención', 'description': 'Mantenedor 2: tipos de atención y sus sub atenciones.'},
        {'name': 'Atenciones', 'description': 'Transacción: atenciones ciudadanas.'},
        {'name': 'Vecinos', 'description': 'Consulta de vecinos para registrar atenciones.'},
    ],
    'ENUM_NAME_OVERRIDES': {
        'EstadoDelegacionEnum': 'api.choices.ESTADOS_DELEGACION',
        'EstadoCatalogoEnum': 'api.choices.ESTADOS_CATALOGO',
        'EstadoAtencionEnum': 'api.choices.ESTADOS_ATENCION',
    },
}
