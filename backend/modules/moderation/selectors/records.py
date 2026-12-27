"""M07: acuse del reportante, expediente del revisor y medidas de la persona afectada."""

from core.paging import paginate
from modules.moderation.models import Decision, Measure, Report, ReviewRequest


def _page(rows, project, page, page_size):
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: map(project, rows[start:stop]),
    )


def receipt_projection(row):
    return {
        "id": row.pk,
        "submitted_at": row.created_at,
        "status": "resolved" if row.decisions.all() else "open",
    }


def report_projection(row):
    return {
        "id": row.pk,
        "opportunity_id": row.opportunity_id,
        "publication_id": row.publication_id,
        "reported_by": row.reported_by_id,
        "reason": row.reason,
        "created_at": row.created_at,
    }


def decision_projection(row):
    return {
        "id": row.pk,
        "report_id": row.report_id,
        "decided_by": row.decided_by_id,
        "outcome": row.outcome,
        "reason": row.reason,
        "content_action": row.content_action,
        "created_at": row.created_at,
    }


def measure_projection(row):
    return {
        "id": row.pk,
        "account_id": row.account_id,
        "source_decision_id": row.source_decision_id,
        "kind": row.kind,
        "starts_at": row.starts_at,
        "ends_at": row.ends_at,
        "note": row.note,
        "revoked_at": row.revoked_at,
        "revoked_by": row.revoked_by_id,
        "created_at": row.created_at,
        "restrictions": [
            {"capability_code": item.capability_id, "context_kind": item.context_kind}
            for item in sorted(row.restrictions.all(), key=lambda item: item.capability_id)
        ],
    }


def review_projection(row):
    decision = next(iter(row.decisions.all()), None)
    return {
        "id": row.pk,
        "measure_id": row.measure_id,
        "requested_by": row.requested_by_id,
        "reason": row.reason,
        "created_at": row.created_at,
        "resolution": {
            "outcome": decision.outcome,
            "reason": decision.reason[:5000],
            "decided_at": decision.created_at,
            "replacement_measure_id": decision.replacement_measure_id,
        }
        if decision
        else None,
    }


def own_reports(*, account_id, page, page_size):
    rows = (
        Report.objects.filter(reported_by_id=account_id)
        .prefetch_related("decisions")
        .order_by("-created_at", "pk")
    )
    return _page(rows, receipt_projection, page, page_size)


def open_reports(*, page, page_size):
    """La cola reúne lo pendiente; lo resuelto se consulta en la auditoría autorizada."""
    rows = Report.objects.filter(decisions__isnull=True).order_by("created_at", "pk")
    return _page(rows, report_projection, page, page_size)


def get_report(report_id):
    row = Report.objects.filter(pk=report_id).first()
    return report_projection(row) if row else None


def _hiding(kind, target_ids):
    return (
        Decision.objects.filter(**{f"report__{kind}_id__in": target_ids}, content_action="hide")
        .select_related("report")
        .order_by("created_at", "pk")
    )


def hiding_decisions(*, kind, target_ids):
    """La última decisión que ocultó cada contenido."""
    return {
        getattr(row.report, f"{kind}_id"): decision_projection(row)
        for row in _hiding(kind, target_ids)
    }


def _measures():
    return Measure.objects.prefetch_related("restrictions")


def own_measures(*, account_id, page, page_size):
    rows = _measures().filter(account_id=account_id).order_by("-created_at", "pk")
    return _page(rows, measure_projection, page, page_size)


def get_measure(measure_id):
    row = _measures().filter(pk=measure_id).first()
    return measure_projection(row) if row else None


def _reviews():
    return ReviewRequest.objects.prefetch_related("decisions")


def own_reviews(*, account_id, page, page_size):
    rows = _reviews().filter(requested_by_id=account_id).order_by("-created_at", "pk")
    return _page(rows, review_projection, page, page_size)


def list_reviews(*, page, page_size):
    return _page(_reviews().order_by("-created_at", "pk"), review_projection, page, page_size)


def get_review(request_id):
    row = _reviews().filter(pk=request_id).first()
    return review_projection(row) if row else None
