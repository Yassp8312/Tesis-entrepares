"""M06: divulgación pública y de gestión; la retirada conserva el registro."""

from django.db.models import F, Q

from core.paging import paginate
from modules.publications.models import Publication
from modules.text_search import matches


def _public(row):
    event = getattr(row, "event_detail", None) if row.kind == "event" else None
    return {
        "id": row.pk,
        "owner_organization_id": row.owner_organization_id,
        "kind": row.kind,
        "title": row.title,
        "body": row.body,
        "event": {
            "event_date": event.event_date,
            "start_time": event.start_time,
            "time_zone": event.time_zone,
            "mode": event.mode,
            "venue": event.venue,
            "participation_url": event.participation_url,
            "contact": {"kind": event.contact_kind, "value": event.contact_value, "label": None}
            if event.contact_kind
            else None,
        }
        if event
        else None,
        "published_at": row.published_at,
    }


def managed_projection(row):
    return {
        **_public(row),
        "owner_account_id": row.owner_account_id,
        "author_id": row.author_id,
        "status": row.status,
        "visibility": row.visibility,
        "row_version": row.row_version,
        "updated_at": row.updated_at,
    }


def _rows():
    return Publication.objects.select_related("event_detail")


def _visible(now):
    return _rows().filter(status="published", visibility="visible", published_at__lte=now)


def _page(rows, project, page, page_size):
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: map(project, rows[start:stop]),
    )


def list_public(*, kind=None, q=None, now, page, page_size):
    rows = _visible(now).order_by("-published_at", "pk")
    if kind:
        rows = rows.filter(kind=kind)
    if q:
        rows = rows.filter(matches(q, "title", "body"))
    return _page(rows, _public, page, page_size)


def get_public(publication_id, *, now):
    row = _visible(now).filter(pk=publication_id).first()
    return _public(row) if row else None


def list_managed(*, account_id, organization_id, page, page_size):
    owner = (
        Q(owner_organization_id=organization_id)
        if organization_id
        else Q(owner_account_id=account_id)
    )
    rows = _rows().filter(owner).exclude(status="draft").order_by("-published_at", "pk")
    return _page(rows, managed_projection, page, page_size)


def get_managed(publication_id):
    row = _rows().filter(pk=publication_id).exclude(status="draft").first()
    return managed_projection(row) if row else None


def list_hidden(*, page, page_size):
    """Contenido que moderación puede volver a mostrar; lo retirado no figura."""
    rows = (
        Publication.objects.filter(visibility="hidden")
        .order_by("-updated_at", "pk")
        .values("id", "title", text=F("body"))
    )
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: list(rows[start:stop]),
    )


def get_responsibles(publication_id):
    return (
        Publication.objects.filter(pk=publication_id)
        .exclude(status="draft")
        .values("id", "owner_account_id", "owner_organization_id", "author_id", "title")
        .first()
    )
