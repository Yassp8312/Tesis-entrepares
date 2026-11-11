"""Recuperación manual: expediente privado y procedimiento explícito del servidor."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

PROCEDURE = "DR-SP03-T06-01"


class RecoveryFailure(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__("La operación de recuperación no puede completarse.")


@dataclass(frozen=True, slots=True)
class RecoveryProtocol:
    reference: str = ""
    trusted_root_ids: frozenset[UUID] = frozenset()

    def __post_init__(self):
        if self.reference not in ("", PROCEDURE) or type(self.reference) is not str:
            raise RecoveryFailure("POLICY_NOT_CONFIGURED")
        if type(self.trusted_root_ids) is not frozenset or any(
            not isinstance(item, UUID) for item in self.trusted_root_ids
        ):
            raise RecoveryFailure("POLICY_NOT_CONFIGURED")


@dataclass(frozen=True, slots=True)
class RecoveryRecord:
    id: UUID
    claimed_email: str = field(repr=False)
    account_id: UUID | None
    reply_contact: str | None = field(repr=False)
    statement: str = field(repr=False)
    status: str
    decided_by: UUID | None
    decided_at: datetime | None
    decision_reason: str | None = field(repr=False)
    created_at: datetime


@dataclass(frozen=True, slots=True)
class RecoveryPage:
    count: int
    page: int
    page_size: int
    results: tuple[RecoveryRecord, ...]
