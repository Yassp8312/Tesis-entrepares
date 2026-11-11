"""Restablecimiento: referencias internas sin credenciales en repr o recibos."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from modules.identity.contracts.registration import EmailConfirmationPolicy


class InvalidPasswordReset(Exception):
    def __init__(self):
        super().__init__("La comprobación no admite este restablecimiento.")


class PasswordResetUnavailable(Exception):
    def __init__(self):
        super().__init__("La configuración de restablecimiento no está disponible.")


@dataclass(frozen=True, slots=True)
class PasswordResetPolicy:
    ttl_seconds: int = 1800
    key_version: str = "v1"

    def __post_init__(self):
        EmailConfirmationPolicy(key_version=self.key_version)
        if type(self.ttl_seconds) is not int or not 60 <= self.ttl_seconds <= 3600:
            raise ValueError("La vigencia técnica de restablecimiento no es válida.")


@dataclass(frozen=True, slots=True)
class ResetCredentials:
    account_id: UUID
    email: str = field(repr=False)
    password: str = field(repr=False)
    last_login: datetime | None = field(repr=False)

    @property
    def pk(self):
        return self.account_id

    @classmethod
    def get_email_field_name(cls):
        return "email"


@dataclass(frozen=True, slots=True)
class PasswordResetClaims:
    challenge_id: UUID
    account_id: UUID
    expires_at: str
    key_version: str
    email_snapshot: str = field(repr=False)
    credential_proof: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class PasswordResetReceipt:
    account_id: UUID
    challenge_id: UUID
