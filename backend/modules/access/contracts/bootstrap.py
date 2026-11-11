"""SYS03: designación inicial explícita, sin autoridad derivada de roles técnicos."""

import re
from dataclasses import dataclass, field
from datetime import datetime
from types import MappingProxyType
from uuid import UUID

from core.clock import as_utc
from modules.access.contracts import Scope, ScopeKind

CAPABILITIES = MappingProxyType(
    {
        "academics.scope.manage": "Gestionar ámbitos académicos",
        "academics.verification.review": "Revisar respaldo personal",
        "academics.researcher.request": "Solicitar distinción de investigador",
        "academics.researcher.award": "Conceder distinción de investigador",
        "academics.domain.manage": "Gestionar dominios institucionales",
        "organizations.verification.review": "Revisar organizaciones",
        "publications.highlight": "Gestionar destacados",
        "moderation.review": "Revisar moderación",
        "identity.recovery.review": "Revisar recuperación de cuentas",
        "audit.read": "Consultar auditoría autorizada",
    }
)
ACADEMIC_CAPABILITIES = frozenset(
    {
        "academics.scope.manage",
        "academics.verification.review",
        "academics.researcher.request",
        "academics.researcher.award",
        "audit.read",
    }
)


class BootstrapFailure(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__("No se puede completar la designación inicial.")


@dataclass(frozen=True, slots=True)
class BootstrapAuthorization:
    grant_id: UUID
    operator_id: UUID
    account_id: UUID
    capability_code: str
    scope: Scope
    valid_from: datetime
    valid_until: datetime | None
    procedure_id: UUID
    evidence_id: UUID
    digest: str = field(repr=False)

    def __post_init__(self):
        for value in (
            self.grant_id,
            self.operator_id,
            self.account_id,
            self.procedure_id,
            self.evidence_id,
        ):
            if not isinstance(value, UUID) or value.int == 0:
                raise BootstrapFailure("configuration")
        if type(self.capability_code) is not str or self.capability_code not in CAPABILITIES:
            raise BootstrapFailure("configuration")
        if type(self.scope) is not Scope or self.scope.kind not in (
            ScopeKind.GLOBAL,
            ScopeKind.ACADEMIC,
        ):
            raise BootstrapFailure("configuration")
        if (
            self.scope.kind is ScopeKind.ACADEMIC
            and self.capability_code not in ACADEMIC_CAPABILITIES
        ):
            raise BootstrapFailure("configuration")
        try:
            object.__setattr__(self, "valid_from", as_utc(self.valid_from))
            if self.valid_until is not None:
                object.__setattr__(self, "valid_until", as_utc(self.valid_until))
                if self.valid_until <= self.valid_from:
                    raise ValueError
        except (TypeError, ValueError, AttributeError):
            raise BootstrapFailure("configuration") from None
        if type(self.digest) is not str or re.fullmatch(r"[0-9a-f]{64}", self.digest) is None:
            raise BootstrapFailure("configuration")


@dataclass(frozen=True, slots=True)
class BootstrapReceipt:
    grant_id: UUID
    created: bool
