"""Proyección propia de identidad: no contiene sesión, hash o facultades."""

from dataclasses import dataclass, field
from uuid import UUID


@dataclass(frozen=True, slots=True)
class AccountIdentityState:
    account_id: UUID
    email: str = field(repr=False)
    email_confirmed: bool
