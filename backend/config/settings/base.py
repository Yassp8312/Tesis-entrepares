"""Configuración común; las credenciales proceden del entorno de proceso."""

from pathlib import Path

from config.environment import database_port, env_list, env_string
from config.frontend import frontend_static_headers, immutable_frontend_file

BASE_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BASE_DIR.parent

SECRET_KEY = env_string("DJANGO_SECRET_KEY", required=True)
DEBUG = False
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ("localhost", "127.0.0.1", "[::1]"))

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "rest_framework",
    "modules.identity.apps.IdentityConfig",
    "modules.profiles.apps.ProfilesConfig",
    "modules.academics.apps.AcademicsConfig",
    "modules.organizations.apps.OrganizationsConfig",
    "modules.access.apps.AccessConfig",
    "modules.audit.apps.AuditConfig",
    "modules.opportunities.apps.OpportunitiesConfig",
    "modules.publications.apps.PublicationsConfig",
    "modules.moderation.apps.ModerationConfig",
    "modules.notifications.apps.NotificationsConfig",
]
MIDDLEWARE = [
    "api.middleware.ApiBoundaryMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "config.session_transactions.AtomicSessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
            ]
        },
    }
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env_string("POSTGRES_DB", "entrepares_development"),
        "USER": env_string("POSTGRES_USER", "entrepares"),
        "PASSWORD": env_string("POSTGRES_PASSWORD"),
        "HOST": env_string("POSTGRES_HOST", "127.0.0.1"),
        "PORT": database_port(),
        "CONN_MAX_AGE": 0,
        "OPTIONS": {"connect_timeout": 5},
    }
}

AUTH_USER_MODEL = "identity.Account"
AUTHENTICATION_BACKENDS = ["config.authentication.EmailBackend"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
# La unicidad funcional lower(email) se comprueba en identity.E001.
# El chequeo genérico de Django solo reconoce aquí la unicidad del campo sin función.
SILENCED_SYSTEM_CHECKS = ["auth.W004"]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["api.permissions.DenyUnconfiguredAccess"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["api.parsers.StrictJSONParser"],
    "EXCEPTION_HANDLER": "api.errors.exception_handler",
    "LIST_SERIALIZER_ERRORS_AS_DICT": True,
    "URL_FORMAT_OVERRIDE": None,
}

LANGUAGE_CODE = "es"
TIME_ZONE = "America/Havana"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = True
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
CSRF_FAILURE_VIEW = "api.errors.csrf_failure"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
STATIC_URL = "/static/"
STATIC_ROOT = REPO_DIR / ".cache" / "staticfiles"
FRONTEND_INDEX = REPO_DIR / ".cache" / "web" / "index.html"
FRONTEND_ASSET_MANIFEST = REPO_DIR / ".cache" / "web" / "versioned-assets.json"
STATICFILES_DIRS = [("entrepares", REPO_DIR / ".cache" / "web" / "static" / "entrepares")]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
WHITENOISE_USE_FINDERS = False
WHITENOISE_ALLOW_ALL_ORIGINS = False
WHITENOISE_IMMUTABLE_FILE_TEST = immutable_frontend_file
WHITENOISE_ADD_HEADERS_FUNCTION = frontend_static_headers
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
DEFAULT_FROM_EMAIL = env_string("DEFAULT_FROM_EMAIL", "no-reply@entrepares.invalid")

# Claves solo en memoria/configuración. Cambiar SECRET_KEY invalida los enlaces v1
# pendientes salvo que se configure un anillo explícito con la clave anterior.
EMAIL_CONFIRMATION_SIGNING_KEYS = {"v1": SECRET_KEY}
EMAIL_CONFIRMATION_ACTIVE_KEY_VERSION = "v1"
EMAIL_CONFIRMATION_PUBLIC_ORIGIN = env_string("EMAIL_CONFIRMATION_PUBLIC_ORIGIN")
# PB03 pendiente: no se concede respaldo por el mero texto del dominio.
EMAIL_CONFIRMATION_DOMAIN_PROCEDURE = env_string("EMAIL_CONFIRMATION_DOMAIN_PROCEDURE")

# Finalidad independiente: los salts y el anillo son propios de restablecimiento.
PASSWORD_RESET_SIGNING_KEYS = {"v1": SECRET_KEY}
PASSWORD_RESET_ACTIVE_KEY_VERSION = "v1"
PASSWORD_RESET_PUBLIC_ORIGIN = env_string("PASSWORD_RESET_PUBLIC_ORIGIN")

# Adopción del procedimiento manual y UUID de concesiones raíz confiadas.
# Vacío por defecto; no crea facultades por título, correo o banderas técnicas.
RECOVERY_PROCEDURE = env_string("RECOVERY_PROCEDURE")
RECOVERY_TRUSTED_ROOT_IDS = env_list("RECOVERY_TRUSTED_ROOT_IDS")

# SYS03: ruta absoluta a registro privado y huella de sus bytes aprobados.
INITIAL_AUTHORITY_MANIFEST = env_string("INITIAL_AUTHORITY_MANIFEST")
INITIAL_AUTHORITY_SHA256 = env_string("INITIAL_AUTHORITY_SHA256")

# API011: confianza y condiciones explícitas; no proceden de la sesión o cliente.
ACCESS_TRUSTED_ROOT_IDS = env_list("ACCESS_TRUSTED_ROOT_IDS")
ACCESS_POLICY_REFERENCES = env_string("ACCESS_POLICY_REFERENCES", "{}")
ACCESS_ALLOWED_AUDIT_TYPES = env_list("ACCESS_ALLOWED_AUDIT_TYPES")

# Compartida entre procesos: la misma clave debe mantenerse en todo el despliegue.
IDENTITY_LIMITS_SECRET = env_string("IDENTITY_LIMITS_SECRET", SECRET_KEY)
IDENTITY_LIMITS_OVERRIDES = env_string("IDENTITY_LIMITS_OVERRIDES", "{}")
IDENTITY_TRUSTED_PROXY_NETWORKS = env_list("IDENTITY_TRUSTED_PROXY_NETWORKS")

# Clases de entidad con procedimiento de incorporación adoptado; vacío no aprueba ninguna.
ORGANIZATION_ONBOARDING_KINDS = env_list("ORGANIZATION_ONBOARDING_KINDS")
FUNDING_CURRENCIES = env_list("FUNDING_CURRENCIES", ("CUP", "USD", "EUR", "MLC"))
