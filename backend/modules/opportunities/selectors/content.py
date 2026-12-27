"""M05: consulta pública con vencimiento efectivo y proyección de gestión del titular."""

from django.db.models import Exists, F, OuterRef, Q

from core.contacts import external_url
from core.paging import paginate
from modules.opportunities.models import Funding, LifecycleEvent, Opportunity
from modules.text_search import matches


def effective_lifecycle(row, now):
    """Un ejecutor atrasado no mantiene activa una oportunidad vencida."""
    return "expired" if row.lifecycle == "active" and row.expires_at <= now else row.lifecycle


def _public(row, now):
    funding = getattr(row, "funding", None)
    return {
        "id": row.pk,
        "owner_organization_id": row.owner_organization_id,
        "title": row.title,
        "description": row.description,
        "area": row.area,
        "responsible_label": row.responsible_label,
        "needs": [
            {"description": item.description, "discipline_id": item.discipline_id}
            for item in sorted(row.needs.all(), key=lambda item: (item.sort_order, str(item.pk)))
        ],
        "funding": {
            "estimated_amount": f"{funding.estimated_amount:.2f}",
            "currency_code": funding.currency_code,
            "coverage": funding.coverage,
            "payment_kind": funding.payment_kind,
            "payment_detail": funding.payment_detail,
        }
        if funding
        else None,
        "public_contacts": [
            {
                "kind": item.kind,
                "value": item.value,
                "label": item.label,
                "external_url": external_url(kind=item.kind, value=item.value),
            }
            for item in sorted(
                row.public_contacts.all(), key=lambda item: (item.sort_order, str(item.pk))
            )
        ],
        "lifecycle": effective_lifecycle(row, now),
        "published_at": row.published_at,
        "expires_at": row.expires_at,
    }


def managed_projection(row, now):
    return {
        **_public(row, now),
        "owner_account_id": row.owner_account_id,
        "author_id": row.author_id,
        "visibility": row.visibility,
        "row_version": row.row_version,
        "validity_revision": row.validity_revision,
        "updated_at": row.updated_at,
    }


def _rows():
    return Opportunity.objects.select_related("funding").prefetch_related(
        "needs", "public_contacts"
    )


def _visible(now):
    return _rows().filter(
        lifecycle="active", visibility="visible", published_at__lte=now, expires_at__gt=now
    )


def _page(rows, project, now, page, page_size):
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: [project(row, now) for row in rows[start:stop]],
    )


def list_public(*, q=None, area=None, funded=None, now, page, page_size):
    rows = _visible(now).order_by("-published_at", "pk")
    if area:
        rows = rows.filter(matches(area, "area"))
    if funded is not None:
        exists = Exists(Funding.objects.filter(opportunity_id=OuterRef("pk")))
        rows = rows.filter(exists if funded else ~exists)
    if q:
        rows = rows.filter(matches(q, "title", "description", "area"))
    return _page(rows, _public, now, page, page_size)


def get_public(opportunity_id, *, now):
    row = _visible(now).filter(pk=opportunity_id).first()
    return _public(row, now) if row else None


def _owned(account_id, organization_id):
    return (
        Q(owner_organization_id=organization_id)
        if organization_id
        else Q(owner_account_id=account_id)
    )


def list_managed(*, account_id, organization_id, now, page, page_size):
    rows = (
        _rows()
        .filter(_owned(account_id, organization_id))
        .exclude(lifecycle="draft")
        .order_by("-published_at", "pk")
    )
    return _page(rows, managed_projection, now, page, page_size)


def get_managed(opportunity_id, *, now):
    row = _rows().filter(pk=opportunity_id).exclude(lifecycle="draft").first()
    return managed_projection(row, now) if row else None


def list_hidden(*, page, page_size):
    """Contenido que moderación puede volver a mostrar; lo retirado no figura."""
    rows = (
        Opportunity.objects.filter(visibility="hidden")
        .order_by("-updated_at", "pk")
        .values("id", "title", text=F("description"))
    )
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: list(rows[start:stop]),
    )


def get_responsibles(opportunity_id):
    """Titular y autor material; ambos son inmutables tras publicar."""
    return (
        Opportunity.objects.filter(pk=opportunity_id)
        .exclude(lifecycle="draft")
        .values("id", "owner_account_id", "owner_organization_id", "author_id", "title")
        .first()
    )


def list_history(*, opportunity_id, page, page_size):
    rows = LifecycleEvent.objects.filter(opportunity_id=opportunity_id).order_by(
        "-validity_revision"
    )
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: [
            {
                "id": row.pk,
                "opportunity_id": row.opportunity_id,
                "validity_revision": row.validity_revision,
                "event_kind": row.event_kind,
                "actor_id": row.actor_id,
                "from_state": row.from_state,
                "to_state": row.to_state,
                "previous_expires_at": row.previous_expires_at,
                "new_expires_at": row.new_expires_at,
                "created_at": row.created_at,
            }
            for row in rows[start:stop]
        ],
    )


def list_overdue(*, now, limit):
    return tuple(
        Opportunity.objects.filter(lifecycle="active", expires_at__lte=now)
        .order_by("expires_at", "pk")
        .values_list("pk", flat=True)[:limit]
    )
