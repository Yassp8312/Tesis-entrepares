"""M04: solicitud, resolución y representación bajo el ancla de la entidad."""

from django.db import IntegrityError, transaction

from core.problems import Problem, invalid
from modules.organizations.models import Organization, OrganizationVerification, Representation
from modules.organizations.selectors.records import (
    managed_projection,
    representation_projection,
    verification_projection,
)

MAX_PENDING = 3


def request_organization(
    *, account_id, name, kind, institution_id, description, evidence_reference
):
    # La cuenta bloqueada serializa el límite de solicitudes abiertas por persona.
    if (
        OrganizationVerification.objects.filter(
            requested_by_id=account_id, status="pending"
        ).count()
        >= MAX_PENDING
    ):
        raise Problem("STATE_CONFLICT")
    organization = Organization.objects.create(
        name=name,
        kind=kind,
        institution_id=institution_id,
        description=description,
        created_by_id=account_id,
    )
    return verification_projection(
        OrganizationVerification.objects.create(
            organization=organization,
            requested_by_id=account_id,
            evidence_reference=evidence_reference,
        )
    )


def decide_verification(*, verification_id, decision, reason, evidence_reference, reviewer_id, now):
    row = OrganizationVerification.objects.select_for_update().get(pk=verification_id)
    if row.status != "pending":
        raise Problem("STATE_CONFLICT")
    if evidence_reference:
        current = row.evidence_reference
        row.evidence_reference = (
            f"{current}\n\n[Revisión] {evidence_reference}" if current else evidence_reference
        )[:10000]
    if decision == "approved" and not evidence_reference:
        raise invalid(
            "evidence_reference",
            "required",
            "Registra la reunión o los documentos revisados antes de aprobar.",
        )
    row.status, row.decision_reason = decision, reason
    row.decided_by_id, row.decided_at = reviewer_id, now
    row.save()
    return verification_projection(row)


def add_representative(*, organization_id, account_id, granted_by):
    try:
        with transaction.atomic():
            row = Representation.objects.create(
                organization_id=organization_id, account_id=account_id, granted_by_id=granted_by
            )
    except IntegrityError as error:
        if getattr(error.__cause__, "sqlstate", None) == "23505":
            raise Problem("STATE_CONFLICT") from None
        raise
    return representation_projection(row)


def revoke_representative(*, representation_id, organization_id, reason, revoked_by, now):
    """El último representante vigente no se retira: la entidad quedaría sin gestión."""
    open_rows = Representation.objects.select_for_update().filter(
        organization_id=organization_id, revoked_at__isnull=True
    )
    rows = {row.pk: row for row in open_rows.order_by("pk")}
    row = rows.get(representation_id)
    if row is None or len(rows) == 1:
        raise Problem("STATE_CONFLICT")
    row.revoked_at = max(now, row.created_at)
    row.revoked_by_id, row.revocation_reason = revoked_by, reason
    row.save(update_fields=("revoked_at", "revoked_by", "revocation_reason"))
    return representation_projection(row)


def update_organization(*, organization_id, expected_updated_at, changes):
    row = Organization.objects.select_for_update().get(pk=organization_id)
    if row.updated_at != expected_updated_at:
        raise Problem("VERSION_CONFLICT")
    for name, value in changes.items():
        setattr(row, name, value)
    row.save(update_fields=tuple(changes))
    return managed_projection(row)
