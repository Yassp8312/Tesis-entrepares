"""M08: proyecciones de gobierno; el llamador aplica el alcance autorizado."""

from django.db.models import Q

from core.paging import paginate
from modules.access.models import Capability, Grant


def grant_projection(row):
    return {
        "id": row.pk,
        "account_id": row.account_id,
        "capability_code": row.capability_id,
        "scope_kind": row.scope_kind,
        "academic_scope_id": row.academic_scope_id,
        "organization_id": row.organization_id,
        "granted_by": row.granted_by_id,
        "parent_grant_id": row.parent_grant_id,
        "source": row.source,
        "valid_from": row.valid_from,
        "valid_until": row.valid_until,
        "ended_at": row.ended_at,
        "ended_by": row.ended_by_id,
        "end_reason": row.end_reason,
        "created_at": row.created_at,
    }


def get_grant(grant_id):
    row = Grant.objects.filter(pk=grant_id).first()
    return grant_projection(row) if row else None


def list_capabilities(*, codes, page, page_size):
    rows = Capability.objects.filter(pk__in=codes, is_delegable=True).order_by("pk")
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: (
            {"code": row.pk, "description": row.description, "is_delegable": row.is_delegable}
            for row in rows[start:stop]
        ),
    )


def list_grants(*, reaches, academic_scope_id=None, page, page_size):
    """`reaches`: capacidad → None si es global, o los ámbitos académicos cubiertos."""
    allowed = Q(pk__in=())
    for code, scopes in reaches.items():
        condition = Q(capability_id=code)
        if scopes is not None:
            condition &= Q(scope_kind="academic", academic_scope_id__in=scopes)
        allowed |= condition
    rows = Grant.objects.filter(allowed).order_by("-created_at", "pk")
    if academic_scope_id:
        rows = rows.filter(academic_scope_id=academic_scope_id)
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: map(grant_projection, rows[start:stop]),
    )


def has_live_reviewer(*, capability, scope_ids, now, exclude):
    """Existe algún destinatario formal; su cadena se comprueba al resolver."""
    return (
        Grant.objects.filter(
            Q(scope_kind="global") | Q(scope_kind="academic", academic_scope_id__in=scope_ids),
            Q(valid_until__isnull=True) | Q(valid_until__gt=now),
            capability_id=capability,
            ended_at__isnull=True,
            valid_from__lte=now,
        )
        .exclude(account_id=exclude)
        .exists()
    )
