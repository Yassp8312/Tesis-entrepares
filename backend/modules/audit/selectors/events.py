"""M10: historial mínimo filtrado por tipo de decisión y ámbito autorizados."""

from django.db.models import Q

from core.paging import paginate
from modules.audit.models import AuditEvent


def _projection(row):
    return {
        "id": row.pk,
        "actor_kind": row.actor_kind,
        "actor_account_id": row.actor_account_id,
        "context_kind": row.context_kind,
        "organization_id": row.organization_id,
        "academic_scope_id": row.academic_scope_id,
        "action_code": row.action_code,
        "resource_kind": row.resource_kind,
        "resource_id": row.resource_id,
        "occurred_at": row.occurred_at,
        "reason": row.reason,
        "before_state": row.before_state,
        "after_state": row.after_state,
        "correlation_id": row.correlation_id,
    }


def _allowed(types, scopes):
    condition = Q(pk__in=())
    for value in types:
        # Un tipo autoriza su código exacto o su familia: «moderation» o «moderation.decide».
        condition |= Q(action_code=value) | Q(action_code__startswith=value + ".")
    rows = AuditEvent.objects.filter(condition)
    return rows if scopes is None else rows.filter(academic_scope_id__in=scopes)


def list_events(*, types, scopes, resource_id=None, action_code=None, page, page_size):
    rows = _allowed(types, scopes).order_by("-occurred_at", "pk")
    if resource_id:
        rows = rows.filter(resource_id=resource_id)
    if action_code:
        rows = rows.filter(action_code=action_code)
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: map(_projection, rows[start:stop]),
    )


def get_event(event_id, *, types, scopes):
    row = _allowed(types, scopes).filter(pk=event_id).first()
    return _projection(row) if row else None
