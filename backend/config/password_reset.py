"""Configuración propia de recuperación; no se acepta origen aportado por HTTP."""

from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

from modules.identity.contracts.password_reset import PasswordResetUnavailable
from modules.identity.password_reset_signing import PasswordResetSigner
from modules.identity.signing import ConfirmationSigningKey


def password_reset_signer():
    keys = settings.PASSWORD_RESET_SIGNING_KEYS
    if type(keys) is not dict:
        raise PasswordResetUnavailable()
    return PasswordResetSigner(
        keys=tuple(ConfirmationSigningKey(version, secret) for version, secret in keys.items()),
        active_version=settings.PASSWORD_RESET_ACTIVE_KEY_VERSION,
    )


def password_reset_origin():
    # Un origen específico vacío reutiliza el origen explícito de confirmación.
    origin = settings.PASSWORD_RESET_PUBLIC_ORIGIN
    if origin == "":
        origin = settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN
    try:
        if type(origin) is not str:
            raise ValueError
        parsed = urlsplit(origin)
        allowed_http = settings.DEBUG and parsed.hostname in ("localhost", "127.0.0.1", "::1")
        if (
            not origin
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
        raise PasswordResetUnavailable() from None
    return origin.rstrip("/")
