"""M04: proyecciones pública, de gestión y de expediente, siempre separadas."""

from core.paging import paginate
from modules.organizations.models import Organization, OrganizationVerification, Representation


def _is_verified(organization_id):
    return OrganizationVerification.objects.filter(
        organization_id=organization_id, status="approved"
    ).exists()


def _public(row, verified):
    return {
        "id": row.pk,
        "name": row.name,
        "kind": row.kind,
        "description": row.description,
        "verified": verified,
    }


def managed_projection(row):
    return {
        **_public(row, _is_verified(row.pk)),
        "institution_id": row.institution_id,
        "updated_at": row.updated_at,
    }


def verification_projection(row):
    return {
        "id": row.pk,
        "organization_id": row.organization_id,
        "requested_by": row.requested_by_id,
        "status": row.status,
        "evidence_reference": row.evidence_reference,
        "decided_by": row.decided_by_id,
        "decided_at": row.decided_at,
        "decision_reason": row.decision_reason,
        "created_at": row.created_at,
    }


def representation_projection(row):
    return {
        "id": row.pk,
        "organization_id": row.organization_id,
        "account_id": row.account_id,
        "granted_by": row.granted_by_id,
        "revoked_at": row.revoked_at,
        "revoked_by": row.revoked_by_id,
        "revocation_reason": row.revocation_reason,
        "created_at": row.created_at,
    }


def get_public(organization_id):
    """Una entidad sin aprobación no se distingue de una inexistente."""
    row = Organization.objects.filter(pk=organization_id).first()
    return _public(row, True) if row and _is_verified(organization_id) else None


def get_managed(organization_id):
    row = Organization.objects.filter(pk=organization_id).first()
    return managed_projection(row) if row else None


def verified_names(organization_ids):
    return dict(Organization.objects.filter(pk__in=set(organization_ids)).values_list("id", "name"))


def list_verifications(*, requested_by=None, page, page_size):
    rows = OrganizationVerification.objects.order_by("-created_at", "pk")
    if requested_by:
        rows = rows.filter(requested_by_id=requested_by)
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: map(verification_projection, rows[start:stop]),
    )


def get_verification(verification_id, *, requested_by=None):
    rows = OrganizationVerification.objects.filter(pk=verification_id)
    if requested_by:
        rows = rows.filter(requested_by_id=requested_by)
    row = rows.first()
    return verification_projection(row) if row else None


def list_representatives(*, organization_id, page, page_size):
    rows = Representation.objects.filter(organization_id=organization_id).order_by(
        "-created_at", "pk"
    )
    return paginate(
        count=rows.count(),
        page=page,
        page_size=page_size,
        fetch=lambda start, stop: map(representation_projection, rows[start:stop]),
    )


def get_representation(*, organization_id, representation_id):
    row = Representation.objects.filter(
        pk=representation_id, organization_id=organization_id
    ).first()
    return representation_projection(row) if row else None


def current_representatives(organization_id):
    return tuple(
        Representation.objects.filter(organization_id=organization_id, revoked_at__isnull=True)
        .order_by("account_id")
        .values_list("account_id", flat=True)
    )
