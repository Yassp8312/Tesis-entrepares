"""Hechos de la única capacidad global de revisión de recuperación, con anclas M08."""

from django.db import connection

from modules.access.contracts import CapabilityFacts, GrantFacts, GrantSource, Scope
from modules.access.models import Capability, Grant

CODE = "identity.recovery.review"


def get_recovery_authority(*, lock=False):
    if lock and not connection.in_atomic_block:
        raise RuntimeError("Los hechos de revisión requieren transacción del coordinador.")
    # Orden: cuentas M01 ordenadas, catálogo M08 y concesiones ordenadas. Los
    # futuros escritores de concesiones deben conservar estas mismas anclas.
    capabilities = Capability.objects.filter(pk=CODE)
    if lock:
        capabilities = capabilities.select_for_update()
    capability = capabilities.first()
    if capability is None:
        return (), ()
    rows = Grant.objects.filter(capability_id=CODE, scope_kind="global").order_by("pk")
    if lock:
        rows = rows.select_for_update(of=("self",))
    grants = tuple(
        GrantFacts(
            row.pk,
            row.account_id,
            row.capability_id,
            Scope(),
            row.granted_by_id,
            GrantSource(row.source),
            row.valid_from,
            row.valid_until,
            row.ended_at,
            row.parent_grant_id,
        )
        for row in rows
    )
    return (CapabilityFacts(CODE, capability.is_delegable),), grants
