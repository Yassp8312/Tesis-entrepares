"""M03: expedientes privados de respaldo, distinción y dominios, por alcance autorizado."""

from django.db.models import Q

from core.paging import paginate
from modules.academics.models import (
    InstitutionalDomain,
    PersonalVerification,
    ResearcherAward,
    ResearcherRequest,
)


def _own_verification(row):
    return {
        "id": row.pk,
        "method": row.method,
        "status": row.status,
        "academic_scope_id": row.academic_scope_id,
        "evidence_reference": row.evidence_reference,
        "decided_at": row.decided_at,
        "decision_reason": row.decision_reason,
        "created_at": row.created_at,
    }


def verification_projection(row):
    return {
        **_own_verification(row),
        "account_id": row.account_id,
        "decided_by": row.decided_by_id,
    }


def request_projection(row):
    return {
        "id": row.pk,
        "account_id": row.account_id,
        "academic_scope_id": row.academic_scope_id,
        "requested_by": row.requested_by_id,
        "justification": row.justification,
        "decision": row.decision,
        "decided_by": row.decided_by_id,
        "decided_at": row.decided_at,
        "decision_reason": row.decision_reason,
        "created_at": row.created_at,
    }


def domain_projection(row):
    return {
        "id": row.pk,
        "domain_ascii": row.domain_ascii,
        "institution_id": row.institution_id,
        "status": row.status,
        "evidence_reference": row.evidence_reference,
        "decided_by": row.decided_by_id,
        "decided_at": row.decided_at,
        "created_at": row.created_at,
    }


def _page(rows, project, page, page_size):
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: map(project, rows[start:stop]),
    )


def own_verifications(*, account_id, page, page_size):
    rows = PersonalVerification.objects.filter(account_id=account_id).order_by("-created_at", "pk")
    return _page(rows, _own_verification, page, page_size)


def own_verification_projection(row):
    return _own_verification(row)


def list_verifications(*, scopes, academic_scope_id=None, status=None, page, page_size):
    """`scopes=None` corresponde a una facultad global sobre expedientes manuales."""
    rows = PersonalVerification.objects.filter(method="manual").order_by("created_at", "pk")
    if scopes is not None:
        rows = rows.filter(academic_scope_id__in=scopes)
    if academic_scope_id:
        rows = rows.filter(academic_scope_id=academic_scope_id)
    if status:
        rows = rows.filter(status=status)
    return _page(rows, verification_projection, page, page_size)


def get_verification(verification_id):
    row = PersonalVerification.objects.filter(pk=verification_id, method="manual").first()
    return verification_projection(row) if row else None


def list_requests(*, account_id, scopes, page, page_size):
    rows = ResearcherRequest.objects.order_by("-created_at", "pk")
    if scopes is not None:
        rows = rows.filter(Q(requested_by_id=account_id) | Q(academic_scope_id__in=scopes))
    return _page(rows, request_projection, page, page_size)


def get_request(request_id):
    row = ResearcherRequest.objects.filter(pk=request_id).first()
    return request_projection(row) if row else None


def award_projection(row):
    return {
        "id": row.pk,
        "account_id": row.account_id,
        "academic_scope_id": row.academic_scope_id,
        "awarded_by": row.awarded_by_id,
        "justification": row.justification,
        "awarded_at": row.created_at,
        "ended_at": row.ended_at,
        "ended_by": row.ended_by_id,
    }


def list_awards(*, scopes, academic_scope_id=None, page, page_size):
    """`scopes=None` corresponde a una facultad global."""
    rows = ResearcherAward.objects.order_by("-created_at", "pk")
    if scopes is not None:
        rows = rows.filter(academic_scope_id__in=scopes)
    if academic_scope_id:
        rows = rows.filter(academic_scope_id=academic_scope_id)
    return _page(rows, award_projection, page, page_size)


def get_award(award_id):
    row = ResearcherAward.objects.filter(pk=award_id).first()
    return award_projection(row) if row else None


def has_award(*, account_id, academic_scope_id):
    return ResearcherAward.objects.filter(
        account_id=account_id, academic_scope_id=academic_scope_id, ended_at__isnull=True
    ).exists()


def list_domains(*, page, page_size):
    return _page(
        InstitutionalDomain.objects.order_by("domain_ascii"), domain_projection, page, page_size
    )
