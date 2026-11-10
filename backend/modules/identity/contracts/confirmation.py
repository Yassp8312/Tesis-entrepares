"""Comprobaciones privadas; los enlaces y direcciones nunca forman parte del recibo."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID


class InvalidConfirmation(Exception):
    def __init__(self):
        super().__init__("La comprobación no admite esta operación.")


class ConfirmationUnavailable(Exception):
    def __init__(self):
        super().__init__("La configuración de confirmación no está disponible.")


@dataclass(frozen=True, slots=True)
class ConfirmationData:
    challenge_id: UUID
    account_id: UUID
    purpose: str
    key_version: str
    created_at: datetime
    expires_at: datetime
    consumed_at: datetime | None
    invalidated_at: datetime | None
    email_snapshot: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class ConfirmationClaims:
    challenge_id: UUID
    account_id: UUID
    expires_at: str
    key_version: str
    email_snapshot: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class ConfirmedEmail:
    account_id: UUID
    challenge_id: UUID
    consumed_at: datetime
    email: str = field(repr=False)
