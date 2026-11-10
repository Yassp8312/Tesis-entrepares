"""Evidencia interna procedente del consumo M01; nunca entrada HTTP."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from core.clock import as_utc


@dataclass(frozen=True, slots=True)
class AutomaticBackingEvidence:
    account_id: UUID
    challenge_id: UUID
    domain_id: UUID
    confirmed_at: datetime
    procedure_reference: str = field(repr=False)

    def __post_init__(self):
        if any(
            not isinstance(value, UUID)
            for value in (self.account_id, self.challenge_id, self.domain_id)
        ):
            raise TypeError("Se requieren referencias internas de respaldo.")
        as_utc(self.confirmed_at)
        if (
            type(self.procedure_reference) is not str
            or not self.procedure_reference.strip()
            or len(self.procedure_reference) > 1000
        ):
            raise ValueError("El respaldo requiere un procedimiento acreditado.")
