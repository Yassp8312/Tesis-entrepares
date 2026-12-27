"""Desarrollo local sobre PostgreSQL, sin alterar la configuración de producción."""

import json

from config import demo
from config.environment import env_bool, env_string

from .base import *  # noqa: F403

DEBUG = env_bool("DJANGO_DEBUG", True)
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

# Las decisiones provisionales de DR-E01 se activan solo aquí para recorrer todas las
# funciones. Producción exige declararlas de forma explícita en su propio entorno.
if DEBUG:
    EMAIL_CONFIRMATION_PUBLIC_ORIGIN = (
        EMAIL_CONFIRMATION_PUBLIC_ORIGIN or "http://127.0.0.1:8000"  # noqa: F405
    )
    EMAIL_CONFIRMATION_DOMAIN_PROCEDURE = (
        EMAIL_CONFIRMATION_DOMAIN_PROCEDURE or demo.REFERENCE  # noqa: F405
    )
    ACCESS_TRUSTED_ROOT_IDS = ACCESS_TRUSTED_ROOT_IDS or demo.ROOT_IDS  # noqa: F405
    ACCESS_ALLOWED_AUDIT_TYPES = ACCESS_ALLOWED_AUDIT_TYPES or list(demo.AUDIT_TYPES)  # noqa: F405
    if ACCESS_POLICY_REFERENCES.strip() in ("", "{}"):  # noqa: F405
        ACCESS_POLICY_REFERENCES = json.dumps(dict.fromkeys(demo.CONDITIONS, demo.REFERENCE))
    RECOVERY_PROCEDURE = RECOVERY_PROCEDURE or demo.RECOVERY_PROCEDURE  # noqa: F405
    RECOVERY_TRUSTED_ROOT_IDS = RECOVERY_TRUSTED_ROOT_IDS or demo.RECOVERY_ROOT_IDS  # noqa: F405
    ORGANIZATION_ONBOARDING_KINDS = ORGANIZATION_ONBOARDING_KINDS or [  # noqa: F405
        "university",
        "private",
        "state_other",
        "other",
    ]

# Un servidor de prueba local (Mailpit, por ejemplo) permite abrir los enlaces enviados.
if env_string("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = env_string("EMAIL_HOST")
    EMAIL_PORT = int(env_string("EMAIL_PORT", "1025"))
    EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)
