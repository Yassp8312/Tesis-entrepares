"""M03: catálogos públicos y respaldos visibles; sin expedientes ni evidencia."""

from django.db import connection
from django.db.models.functions import Lower

from core.paging import paginate
from modules.academics.models import (
    AcademicScope,
    Discipline,
    Institution,
    ResearcherAward,
)
from modules.text_search import Fold, pattern


def _discipline(row):
    return {"id": row.pk, "name": row.name, "origin": row.origin}


def _institution(row):
    return {"id": row.pk, "name": row.name, "origin": row.origin, "kind": row.kind}


def _listing(rows, project, *, q, page, page_size):
    if q:
        rows = rows.alias(search=Fold("name")).filter(search__contains=pattern(q))
    rows = rows.order_by(Lower("name"), "pk")
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: map(project, rows[start:stop]),
    )


def list_institutions(*, q=None, page, page_size):
    return _listing(Institution.objects.all(), _institution, q=q, page=page, page_size=page_size)


def list_disciplines(*, q=None, page, page_size):
    return _listing(Discipline.objects.all(), _discipline, q=q, page=page, page_size=page_size)


def describe_disciplines(ids):
    return {row.pk: _discipline(row) for row in Discipline.objects.filter(pk__in=set(ids))}


def describe_institutions(ids):
    return {row.pk: _institution(row) for row in Institution.objects.filter(pk__in=set(ids))}


def scope_projection(row):
    return {
        "id": row.pk,
        "institution_id": row.institution_id,
        "parent_id": row.parent_id,
        "name": row.name,
        "kind": row.kind,
    }


def list_scopes(*, institution_id=None, page, page_size):
    rows = AcademicScope.objects.order_by(Lower("name"), "pk")
    if institution_id:
        rows = rows.filter(institution_id=institution_id)
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: map(scope_projection, rows[start:stop]),
    )


def get_scope(scope_id):
    row = AcademicScope.objects.filter(pk=scope_id).first()
    return scope_projection(row) if row else None


def badge_projection(row):
    return {
        "id": row.pk,
        "academic_scope_id": row.academic_scope_id,
        "scope_name": row.academic_scope.name,
        "awarded_at": row.created_at,
    }


def active_badges(account_ids):
    result = {account_id: [] for account_id in account_ids}
    for row in (
        ResearcherAward.objects.filter(account_id__in=result, ended_at__isnull=True)
        .select_related("academic_scope")
        .order_by("created_at", "pk")
    ):
        result[row.account_id].append(badge_projection(row))
    return result


def verified_accounts(account_ids):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT account_id FROM model_personal_verification WHERE is_verified AND account_id = ANY(%s)",
            [list(account_ids)],
        )
        return {row[0] for row in cursor.fetchall()}


def researcher_accounts():
    """Subconsulta de cuentas con distinción vigente; se combina en la búsqueda de M02."""
    return ResearcherAward.objects.filter(ended_at__isnull=True).values("account_id")
