"""M06: destacados vigentes y su historial de gestión."""

from django.db.models import Q

from core.paging import paginate
from modules.publications.models import Highlight


def highlight_projection(row):
    return {
        "id": row.pk,
        "opportunity_id": row.opportunity_id,
        "publication_id": row.publication_id,
        "granted_by": row.granted_by_id,
        "starts_at": row.starts_at,
        "ends_at": row.ends_at,
        "revoked_at": row.revoked_at,
        "revoked_by": row.revoked_by_id,
        "created_at": row.created_at,
    }


def highlighted(kind, ids, now):
    """Contenidos con destacado vigente; vencer el plazo no necesita un ejecutor."""
    field = f"{kind}_id"
    return set(
        Highlight.objects.filter(
            Q(ends_at__isnull=True) | Q(ends_at__gt=now),
            revoked_at__isnull=True,
            starts_at__lte=now,
            **{f"{field}__in": ids},
        ).values_list(field, flat=True)
    )


def list_highlights(*, page, page_size):
    rows = Highlight.objects.order_by("-created_at", "pk")
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: map(highlight_projection, rows[start:stop]),
    )
