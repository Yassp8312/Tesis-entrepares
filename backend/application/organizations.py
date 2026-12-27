"""SP07 y SP08: solicitud, revisión, perfil y representación de entidades."""

from django.db import transaction

from application.authority import load_authority, organization_context
from core.problems import Problem, invalid
from modules.academics.selectors import catalog
from modules.access.contracts import Action, ResourceFacts, ResourceKind
from modules.audit.contracts import AuditReason, AuditState
from modules.organizations.commands import records as commands
from modules.organizations.selectors import records


def request_organization(session, *, evidence_reference=None, institution_id, **data):
    with transaction.atomic():
        authority = load_authority(session, lock=True)
        if institution_id and institution_id not in catalog.describe_institutions([institution_id]):
            raise invalid("institution_id", "not_found", "La institución no existe.")
        result = commands.request_organization(
            account_id=authority.account_id,
            institution_id=institution_id,
            evidence_reference=evidence_reference,
            **data,
        )
        authority.audit(
            "organizations.verification.request",
            "organizations.verification",
            result["id"],
            reason=AuditReason.CREATED,
            after=AuditState.PENDING,
            related_id=result["organization_id"],
        )
        return result


def own_requests(session, *, page, page_size):
    authority = load_authority(session)
    return records.list_verifications(
        requested_by=authority.account_id, page=page, page_size=page_size
    )


def own_request(session, *, verification_id):
    authority = load_authority(session)
    row = records.get_verification(verification_id, requested_by=authority.account_id)
    if row is None:
        raise Problem("NOT_FOUND")
    return row


def _reviewer(session, **anchors):
    authority = load_authority(session, **anchors)
    authority.require(
        Action.ORGANIZATION_VERIFICATION_REVIEW,
        ResourceFacts(ResourceKind.ORGANIZATION_VERIFICATION),
    )
    return authority


def review_queue(session, *, page, page_size):
    _reviewer(session)
    return records.list_verifications(page=page, page_size=page_size)


def review_detail(session, *, verification_id):
    _reviewer(session)
    row = records.get_verification(verification_id)
    if row is None:
        raise Problem("NOT_FOUND")
    return row


def decide(session, *, verification_id, decision, reason, evidence_reference=None):
    """La persona solicitante acreditada en la revisión es el primer representante."""
    before = review_detail(session, verification_id=verification_id)
    requester = before["requested_by"]
    organization_id = before["organization_id"]
    with transaction.atomic():
        authority = _reviewer(
            session, lock=True, accounts=(requester,), organizations=(organization_id,)
        )
        if requester == authority.account_id:
            raise Problem("FORBIDDEN")
        if decision == "approved":
            kind = records.get_managed(organization_id)["kind"]
            if kind not in session.policy.onboarding_kinds:
                raise Problem("POLICY_NOT_CONFIGURED")
            if not any(row.account_id == requester and row.is_active for row in authority.accounts):
                raise Problem("STATE_CONFLICT")
        result = commands.decide_verification(
            verification_id=verification_id,
            decision=decision,
            reason=reason,
            evidence_reference=evidence_reference,
            reviewer_id=authority.account_id,
            now=authority.now(),
        )
        authority.audit(
            "organizations.verification.review",
            "organizations.verification",
            verification_id,
            reason=AuditReason.APPROVED if decision == "approved" else AuditReason.REJECTED,
            before=AuditState.PENDING,
            after=AuditState(decision),
            related_id=organization_id,
        )
        if decision == "approved":
            representation = commands.add_representative(
                organization_id=organization_id,
                account_id=requester,
                granted_by=authority.account_id,
            )
            authority.audit(
                "organizations.representation.create",
                "organizations.representation",
                representation["id"],
                reason=AuditReason.CREATED,
                after=AuditState.ACTIVE,
                related_id=requester,
            )
        return result


def public_organization(session, *, organization_id):
    row = records.get_public(organization_id)
    if row is None:
        raise Problem("NOT_FOUND")
    return row


def _manager(session, organization_id, *, lock=False, accounts=()):
    authority = load_authority(session, lock=lock, accounts=accounts)
    authority.require(
        Action.ORGANIZATION_MANAGE,
        ResourceFacts(ResourceKind.ORGANIZATION, id=organization_id),
        organization_context(organization_id),
    )
    return authority


def managed(session, *, organization_id):
    _manager(session, organization_id)
    return records.get_managed(organization_id)


def update(session, *, organization_id, expected_updated_at, **changes):
    if not changes:
        raise invalid("$", "empty", "Indica al menos un dato que quieras cambiar.")
    with transaction.atomic():
        authority = _manager(session, organization_id, lock=True)
        result = commands.update_organization(
            organization_id=organization_id,
            expected_updated_at=expected_updated_at,
            changes=changes,
        )
        authority.audit(
            "organizations.manage",
            "organizations.organization",
            organization_id,
            reason=AuditReason.UPDATED,
            organization_id=organization_id,
        )
        return result


def representatives(session, *, organization_id, page, page_size):
    _manager(session, organization_id)
    return records.list_representatives(
        organization_id=organization_id, page=page, page_size=page_size
    )


def designate(session, *, organization_id, account_id):
    with transaction.atomic():
        authority = _manager(session, organization_id, lock=True, accounts=(account_id,))
        if not any(row.account_id == account_id and row.is_active for row in authority.accounts):
            raise invalid("account_id", "not_found", "La cuenta no existe o no está disponible.")
        result = commands.add_representative(
            organization_id=organization_id,
            account_id=account_id,
            granted_by=authority.account_id,
        )
        authority.audit(
            "organizations.representation.create",
            "organizations.representation",
            result["id"],
            reason=AuditReason.CREATED,
            after=AuditState.ACTIVE,
            organization_id=organization_id,
            related_id=account_id,
        )
        return result


def revoke(session, *, organization_id, representation_id, reason):
    _manager(session, organization_id)
    before = records.get_representation(
        organization_id=organization_id, representation_id=representation_id
    )
    if before is None:
        raise Problem("NOT_FOUND")
    with transaction.atomic():
        authority = _manager(session, organization_id, lock=True, accounts=(before["account_id"],))
        result = commands.revoke_representative(
            representation_id=representation_id,
            organization_id=organization_id,
            reason=reason,
            revoked_by=authority.account_id,
            now=authority.now(),
        )
        authority.audit(
            "organizations.representation.revoke",
            "organizations.representation",
            representation_id,
            reason=AuditReason.REVOKED,
            before=AuditState.ACTIVE,
            after=AuditState.CLOSED,
            organization_id=organization_id,
            related_id=before["account_id"],
        )
        return result
