"""API011: proyección privada orientativa, sin credenciales o facultades transferibles."""

from dataclasses import dataclass
from uuid import UUID

from modules.access.contracts import AccessFacts, Condition


class AccessStateUnavailable(Exception):
    def __init__(self, code="POLICY_NOT_CONFIGURED"):
        if code not in ("POLICY_NOT_CONFIGURED", "SERVICE_UNAVAILABLE"):
            raise ValueError("Se requiere un código técnico cerrado.")
        self.code = code
        super().__init__("No se puede preparar la proyección de acceso.")


@dataclass(frozen=True, slots=True)
class AccessProjectionPolicy:
    trusted_root_ids: frozenset[UUID] = frozenset()
    recovery_root_ids: frozenset[UUID] = frozenset()
    configured_conditions: frozenset[Condition] = frozenset()
    allowed_audit_types: frozenset[str] = frozenset()

    def __post_init__(self):
        AccessFacts(
            trusted_root_ids=self.trusted_root_ids,
            configured_conditions=self.configured_conditions,
            allowed_audit_types=self.allowed_audit_types,
        )
        AccessFacts(trusted_root_ids=self.recovery_root_ids)


@dataclass(frozen=True, slots=True)
class OrganizationAccess:
    organization_id: UUID
    name: str
    representation_id: UUID
    capabilities: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class OwnAccessState:
    personal_verified: bool
    personal_capabilities: tuple[str, ...]
    organization_contexts: tuple[OrganizationAccess, ...]
    restriction_summary: tuple[str, ...]
