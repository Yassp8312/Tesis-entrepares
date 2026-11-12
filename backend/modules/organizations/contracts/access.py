"""Datos mínimos de una representación propia; no contiene expedientes privados."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class OwnRepresentation:
    id: UUID
    organization_id: UUID
    name: str
    created_at: datetime
    organization_verified: bool
