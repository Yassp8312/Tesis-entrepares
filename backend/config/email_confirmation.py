"""Configuración de servidor; ninguna URL se deriva de Host o del cuerpo del cliente."""

from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

from modules.identity.contracts.confirmation import ConfirmationUnavailable
from modules.identity.signing import ConfirmationSigner, ConfirmationSigningKey


def confirmation_signer():
    keys = settings.EMAIL_CONFIRMATION_SIGNING_KEYS
    if type(keys) is not dict:
        raise ConfirmationUnavailable()
    return ConfirmationSigner(
        keys=tuple(ConfirmationSigningKey(version, secret) for version, secret in keys.items()),
        active_version=settings.EMAIL_CONFIRMATION_ACTIVE_KEY_VERSION,
    )


def confirmation_origin():
    origin = settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN
    try:
        if type(origin) is not str:
            raise ValueError
        parsed = urlsplit(origin)
        allowed_http = settings.DEBUG and parsed.hostname in ("localhost", "127.0.0.1", "::1")
        if (
            type(origin) is not str
            or not origin
            or origin != origin.strip()
            or not origin.isascii()
            or any(char in origin for char in "\\%?#\r\n\t ")
            or parsed.scheme not in ("http", "https")
            or (parsed.scheme != "https" and not allowed_http)
            or not parsed.hostname
            or "*" in origin
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
            or parsed.port == 0
        ):
            raise ValueError
        URLValidator(schemes=["http", "https"])(origin)
    except (TypeError, ValueError, ValidationError):
        raise ConfirmationUnavailable() from None
    return origin.rstrip("/")


def domain_procedure_reference():
    value = settings.EMAIL_CONFIRMATION_DOMAIN_PROCEDURE
    # Ausente o mal configurada: no impide confirmar el control del correo.
    return value if type(value) is str and value.strip() and len(value) <= 1000 else None
