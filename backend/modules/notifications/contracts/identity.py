"""Intención funcional mínima, separada de los ejemplos transaccionales SP02."""

from dataclasses import dataclass, field
from uuid import UUID

EMAIL_CONFIRMATION_TEMPLATE = "identity.email_confirmation.v1"
PASSWORD_RESET_TEMPLATE = "identity.password_reset.v1"


@dataclass(frozen=True, slots=True)
class EmailConfirmationIntent:
    challenge_id: UUID
    recipient_account_id: UUID
    destination: str = field(repr=False)

    def __post_init__(self):
        if (
            not isinstance(self.challenge_id, UUID)
            or not isinstance(self.recipient_account_id, UUID)
            or type(self.destination) is not str
            or not self.destination.strip()
            or len(self.destination) > 254
        ):
            raise TypeError("La intención requiere referencias y destino privados válidos.")


@dataclass(frozen=True, slots=True)
class PasswordResetIntent:
    challenge_id: UUID
    recipient_account_id: UUID
    destination: str = field(repr=False)

    def __post_init__(self):
        if (
            not isinstance(self.challenge_id, UUID)
            or not isinstance(self.recipient_account_id, UUID)
            or type(self.destination) is not str
            or not self.destination.strip()
            or len(self.destination) > 254
        ):
            raise TypeError("La intención requiere referencias y destino privados válidos.")
