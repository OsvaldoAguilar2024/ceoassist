"""Configuración de CEO Assistant (base: AcompañApp). Todo lo sensible viene de variables de entorno (Railway → Variables)."""
import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(nombre, defecto=False):
    return os.environ.get(nombre, str(defecto)).lower() in ('1', 'true', 'si', 'sí', 'yes')


DEBUG = env_bool('DEBUG', False)
SECRET_KEY = os.environ.get('SECRET_KEY') or ('solo-para-desarrollo-local' if DEBUG else None)
if not SECRET_KEY:
    raise RuntimeError('Falta la variable SECRET_KEY')

# La app vive en una ruta: oatech.com.co/ceoassist (Cloudflare la pasa a Railway). La raíz de oatech.com.co es otra web.
PREFIJO = '/' + os.environ.get('PREFIJO', 'ceoassist').strip('/')
DOMINIOS = [d.strip() for d in os.environ.get('DOMINIOS', 'oatech.com.co,www.oatech.com.co').split(',') if d.strip()]
if os.environ.get('RAILWAY_PUBLIC_DOMAIN'):
    DOMINIOS.append(os.environ['RAILWAY_PUBLIC_DOMAIN'])
ALLOWED_HOSTS = DOMINIOS + ['.oatech.com.co', 'localhost', '127.0.0.1', '.railway.internal', '.up.railway.app', 'healthcheck.railway.app']
CSRF_TRUSTED_ORIGINS = [f'https://{d}' for d in DOMINIOS] + ['https://*.up.railway.app', 'https://*.oatech.com.co']

SITIO_URL = os.environ.get('SITIO_URL') or ('http://localhost:8000' if DEBUG else 'https://oatech.com.co') + PREFIJO

DEMO = env_bool('DEMO', False)

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.forms',
    'cuentas',
    'motor',
    'organizar',
    'asistente',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'motor.analitica.AnaliticaMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'organizar.contexto.marca',
            ],
        },
    },
]

FORM_RENDERER = 'django.forms.renderers.TemplatesSetting'

WSGI_APPLICATION = 'config.wsgi.application'

DATABASES = {
    'default': dj_database_url.config(
        default=f'sqlite:///{BASE_DIR / "db.sqlite3"}', conn_max_age=600, conn_health_checks=True,
    )
}

AUTH_USER_MODEL = 'cuentas.Usuario'
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
]
PASSWORD_RESET_TIMEOUT = 7 * 24 * 3600  # los enlaces para crear contraseña duran 7 días
LOGIN_URL = PREFIJO + '/entrar/'
LOGIN_REDIRECT_URL = PREFIJO + '/'
LOGOUT_REDIRECT_URL = PREFIJO + '/entrar/'

LANGUAGE_CODE = 'es-co'
TIME_ZONE = 'America/Bogota'
USE_I18N = True
USE_TZ = True

STATIC_URL = PREFIJO + '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']
# Respaldo: si un despliegue arranca sin collectstatic (pasó cuando Railway ignoró iniciar.sh), WhiteNoise sirve igual
# las imágenes y archivos de la app directamente desde las carpetas del código.
WHITENOISE_USE_FINDERS = True
WHITENOISE_MAX_AGE = 0 if DEBUG else 86400  # CSS/JS llevan ?v=<versión>; el navegador no los vuelve a pedir en el día
GROQ_API_KEY = os.environ.get('GROQ_API_KEY', '')  # IA de respaldo y voz por internet (Whisper)
IA_POR_DIA = int(os.environ.get('IA_POR_DIA', '20'))  # tope de llamadas a la IA por usuario al día (especificación v2)

# Versión del código publicado (Railway la da en cada despliegue); se usa para que los celulares no se queden con scripts viejos
# Versión que ve la persona (Más y Ajustes). ÚNICO lugar para subirla: +1 en cada PR nuevo (1.53 = PR #53).
VERSION_APP = '1.80'
VERSION_CODIGO = (os.environ.get('RAILWAY_GIT_COMMIT_SHA') or os.environ.get('RAILWAY_DEPLOYMENT_ID') or 'dev')[:10]

STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
}
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024

# La sesión queda abierta 60 días; las cookies solo viven en /ceoassist para no mezclarse con la web de oatech
SESSION_COOKIE_AGE = 60 * 24 * 3600
SESSION_COOKIE_PATH = PREFIJO + '/'
CSRF_COOKIE_PATH = PREFIJO + '/'
SESSION_COOKIE_NAME = 'ceo_sesion'
CSRF_COOKIE_NAME = 'ceo_csrf'
# Cloudflare (Worker) pasa oatech.com.co/ceoassist a Railway y manda el dominio original en X-Forwarded-Host
USE_X_FORWARDED_HOST = True
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# Avisos (Web Push). Si faltan, se generan al arrancar y se guardan en la base de datos.
VAPID_PUBLIC_KEY = os.environ.get('VAPID_PUBLIC_KEY', '')
VAPID_PRIVATE_KEY = os.environ.get('VAPID_PRIVATE_KEY', '')
# Correos del servidor (Resend). La clave la pone Osvaldo en Railway → Variables.
RESEND_API_KEY = os.environ.get('RESEND_API_KEY', '')
CORREO_DESDE = os.environ.get('CORREO_DESDE', 'MiAliada <hola@oatech.com.co>')
CORREO_EQUIPO = os.environ.get('CORREO_EQUIPO', 'hola@oatech.com.co')
VAPID_SUBJECT = os.environ.get('VAPID_SUBJECT', 'mailto:hola@oatech.com.co')

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'consola': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['consola'], 'level': 'INFO'},
    'loggers': {'django': {'handlers': ['consola'], 'level': 'INFO', 'propagate': False}},
}

# Analítica y errores sin datos personales (motor/analitica.py). Osvaldo pega estas variables en Railway; si faltan, no pasa nada.
POSTHOG_KEY = os.environ.get('POSTHOG_KEY', '')
POSTHOG_HOST = os.environ.get('POSTHOG_HOST', 'https://us.i.posthog.com')
SENTRY_DSN = os.environ.get('SENTRY_DSN', '')
SENTRY_ENTORNO = os.environ.get('SENTRY_ENTORNO', 'produccion')
from motor.analitica import iniciar_sentry  # noqa: E402
iniciar_sentry()
