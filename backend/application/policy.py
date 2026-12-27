"""Decisiones operativas del servidor; ninguna procede de la petición."""

from dataclasses import dataclass, field

from modules.access.contracts import Condition
from modules.access.contracts.projection import AccessProjectionPolicy

RESTRICTABLE = (
    "opportunities.publish",
    "opportunities.update",
    "opportunities.close",
    "opportunities.extend",
    "opportunities.reactivate",
    "publications.publish",
    "publications.mutate",
    "moderation.report",
    "directory.read",
)


@dataclass(frozen=True, slots=True)
class OperationalPolicy:
    access: AccessProjectionPolicy = field(default_factory=AccessProjectionPolicy)
    time_zone: str = "America/Havana"
    validity_months: int = 1
    reminder_days: int = 7
    highlight_days: int = 14
    onboarding_kinds: frozenset[str] = frozenset()
    currencies: frozenset[str] = frozenset({"CUP", "USD", "EUR", "MLC"})

    def has(self, condition: Condition):
        return condition in self.access.configured_conditions
