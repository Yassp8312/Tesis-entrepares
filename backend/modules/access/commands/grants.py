"""M08: catálogo, concesiones delegadas y su retiro; la autoridad la decide application."""

from django.db import IntegrityError, transaction

from core.problems import Problem
from modules.access.contracts import ScopeKind
from modules.access.contracts.catalog import CATALOG, CONTENT, DELEGABLE
from modules.access.models import Capability, Grant
from modules.access.selectors.grants import grant_projection


def sync_capabilities():
    """Registra descripciones y delegabilidad adoptadas; no crea ninguna concesión."""
    changed = 0
    for code, description in CATALOG.items():
        values = {"description": description, "is_delegable": code in DELEGABLE}
        row, created = Capability.objects.get_or_create(pk=code, defaults=values)
        if created:
            changed += 1
        elif any(getattr(row, key) != value for key, value in values.items()):
            Capability.objects.filter(pk=code).update(**values)
            changed += 1
    return changed


def ensure_restrictable(codes):
    for code in sorted(set(codes)):
        Capability.objects.get_or_create(
            pk=code, defaults={"description": CONTENT[code], "is_delegable": False}
        )


def create_delegation(*, parent, account_id, scope, valid_until, granted_by, now):
    try:
        with transaction.atomic():
            row = Grant.objects.create(
                account_id=account_id,
                capability_id=parent.capability_code,
                scope_kind=scope.kind.value,
                academic_scope_id=scope.reference_id if scope.kind is ScopeKind.ACADEMIC else None,
                organization_id=(
                    scope.reference_id if scope.kind is ScopeKind.ORGANIZATION else None
                ),
                granted_by_id=granted_by,
                parent_grant_id=parent.id,
                source="delegation",
                valid_from=now,
                valid_until=valid_until,
            )
    except IntegrityError as error:
        diagnostic = getattr(error.__cause__, "diag", None)
        if getattr(diagnostic, "constraint_name", None) == "uq_t33_01":
            raise Problem("STATE_CONFLICT") from None
        raise
    return grant_projection(row)


def end_grant(*, grant_id, reason, ended_by, now):
    row = Grant.objects.select_for_update().get(pk=grant_id)
    if row.ended_at is not None:
        raise Problem("STATE_CONFLICT")
    row.ended_at, row.ended_by_id, row.end_reason = now, ended_by, reason
    row.save(update_fields=("ended_at", "ended_by", "end_reason"))
    return grant_projection(row)
