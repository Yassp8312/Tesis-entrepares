"""M08: concesiones propias y su cierre transitivo de procedencia; sin volcado global."""

from django.db import connection

from modules.access.contracts import CapabilityFacts, GrantFacts, GrantSource, Scope, ScopeKind
from modules.access.models import Capability, Grant


def _grant(row):
    scope = ScopeKind(row.scope_kind)
    return GrantFacts(
        row.pk,
        row.account_id,
        row.capability_id,
        Scope(scope, row.academic_scope_id if scope is ScopeKind.ACADEMIC else row.organization_id),
        row.granted_by_id,
        GrantSource(row.source),
        row.valid_from,
        row.valid_until,
        row.ended_at,
        row.parent_grant_id,
    )


def get_access_grants(*, account_id, lock=False, catalog=False):
    if lock and not connection.in_atomic_block:
        raise RuntimeError("Los hechos de acceso requieren transacción explícita.")
    rows = {
        row.pk: row
        for row in Grant.objects.filter(account_id=account_id, ended_at__isnull=True).order_by("pk")
    }
    frontier = {row.parent_grant_id for row in rows.values() if row.parent_grant_id is not None}
    seen = set(rows)
    while frontier - seen:
        wanted = frontier - seen
        seen.update(wanted)
        parents = tuple(Grant.objects.filter(pk__in=wanted).order_by("pk"))
        rows.update({row.pk: row for row in parents})
        frontier = {row.parent_grant_id for row in parents if row.parent_grant_id is not None}
    if lock:
        capabilities = tuple(
            Capability.objects.filter(pk__in={row.capability_id for row in rows.values()})
            .order_by("pk")
            .select_for_update(of=("self",))
        )
        # Releer tras esperar. Un padre cambiado fuera del cierre leído queda
        # ausente y la política deniega esa cadena hasta una consulta posterior.
        current = Grant.objects.filter(pk__in=rows).order_by("pk").select_for_update(of=("self",))
        return tuple(CapabilityFacts(row.pk, row.is_delegable) for row in capabilities), tuple(
            _grant(row) for row in current
        )
    capabilities = ()
    if catalog:
        codes = {row.capability_id for row in rows.values()}
        capabilities = tuple(
            CapabilityFacts(row.pk, row.is_delegable)
            for row in Capability.objects.filter(pk__in=codes).order_by("pk")
        )
    return capabilities, tuple(_grant(rows[key]) for key in sorted(rows))
