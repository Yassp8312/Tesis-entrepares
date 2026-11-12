"""API011: hechos actuales propietarios, aislamiento de contextos y consulta sin escrituras."""

from dataclasses import replace
from datetime import timedelta

import pytest

from application.access_state import current_access_state
from application.identity.sessions import SessionRequired
from core.clock import FixedClock
from core.correlation import OperationContext
from modules.academics.models import AcademicScope, Institution, PersonalVerification
from modules.access.contracts import Condition
from modules.access.contracts.projection import AccessProjectionPolicy
from modules.access.models import Capability, Grant
from modules.audit.models import AuditEvent
from modules.identity.models import Account
from modules.organizations.models import Organization, OrganizationVerification, Representation

from .test_password_reset import NOW, PASSWORD

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]


class Gateway:
    def __init__(self, account_id):
        self.account_id = account_id

    def current_account_id(self):
        return self.account_id


def context():
    return OperationContext.start(clock=FixedClock(NOW))


@pytest.fixture
def account():
    return Account.objects.create_user("access-person@example.invalid", PASSWORD)


def access(account, policy=AccessProjectionPolicy(), operation=None):
    return current_access_state(
        gateway=Gateway(account.pk), policy=policy, operation=operation or context()
    )


def verification(account):
    institution = Institution.objects.create(
        name="Institución sintética", kind="university", origin="curated"
    )
    scope = AcademicScope.objects.create(
        institution=institution, name="Ámbito sintético", kind="institution"
    )
    return PersonalVerification.objects.create(
        account=account,
        method="manual",
        academic_scope=scope,
        status="approved",
        decided_at=NOW,
        decided_by=account,
        evidence_reference="synthetic-only",
        decision_reason="Respaldo sintético",
    )


def organization(account, *, verified=True, created_at=NOW):
    entity = Organization.objects.create(
        name="Entidad sintética", kind="private", created_by=account
    )
    backing = None
    if verified:
        backing = OrganizationVerification.objects.create(
            organization=entity,
            requested_by=account,
            status="approved",
            decided_at=NOW,
            decided_by=account,
            decision_reason="Aprobación sintética",
            evidence_reference="synthetic-only",
        )
    representation = Representation.objects.create(
        organization=entity, account=account, granted_by=account, created_at=created_at
    )
    return entity, backing, representation


def grant(account, code="identity.recovery.review", **kwargs):
    capability, _ = Capability.objects.get_or_create(
        code=code, defaults={"description": "Capacidad sintética", "is_delegable": True}
    )
    return Grant.objects.create(
        **{
            "account": account,
            "capability": capability,
            "granted_by": account,
            "source": "bootstrap",
            "scope_kind": "global",
            "valid_from": NOW - timedelta(days=1),
            **kwargs,
        }
    )


def policy_for(*grants):
    return AccessProjectionPolicy(
        trusted_root_ids=frozenset(
            row.pk for row in grants if row.capability_id != "identity.recovery.review"
        ),
        recovery_root_ids=frozenset(
            row.pk for row in grants if row.capability_id == "identity.recovery.review"
        ),
        configured_conditions=frozenset({Condition.RECOVERY_PROTOCOL}),
    )


def test_plain_account_read_is_not_a_mutation_or_a_verification(account):
    before = list(Account.objects.values())
    state = access(account)
    assert not state.personal_verified and "directory.read" not in state.personal_capabilities
    assert "profiles.self.manage" in state.personal_capabilities
    assert list(Account.objects.values()) == before and not AuditEvent.objects.exists()
    assert not Grant.objects.exists() and not PersonalVerification.objects.exists()


def test_backing_is_reloaded_after_withdrawal_and_other_approval_can_keep_it(account):
    record = verification(account)
    assert access(account).personal_verified
    PersonalVerification.objects.filter(pk=record.pk).update(status="withdrawn")
    assert not access(account).personal_verified
    second = verification(account)
    assert access(account).personal_verified
    PersonalVerification.objects.filter(pk=second.pk).update(status="withdrawn")
    assert not access(account).personal_verified


def test_representation_works_without_personal_backing_and_revocation_removes_context(account):
    entity, backing, representation = organization(account)
    state = access(account)
    assert not state.personal_verified and len(state.organization_contexts) == 1
    row = state.organization_contexts[0]
    assert row.organization_id == entity.pk and row.representation_id == representation.pk
    assert (
        "directory.read" in row.capabilities and "directory.read" not in state.personal_capabilities
    )
    Representation.objects.filter(pk=representation.pk).update(
        revoked_at=NOW, revoked_by=account, revocation_reason="Retirada sintética"
    )
    assert not access(account).organization_contexts
    replacement = Representation.objects.create(
        organization=entity, account=account, granted_by=account, created_at=NOW
    )
    assert access(account).organization_contexts[0].representation_id == replacement.pk


def test_withdrawn_organization_keeps_live_link_with_no_effective_faculties(account):
    entity, backing, representation = organization(account)
    verification(account)
    OrganizationVerification.objects.filter(pk=backing.pk).update(status="withdrawn")
    state = access(account)
    assert state.personal_verified and "directory.read" in state.personal_capabilities
    assert len(state.organization_contexts) == 1 and not state.organization_contexts[0].capabilities


def test_future_and_other_accounts_representations_are_not_returned(account):
    organization(account, created_at=NOW + timedelta(seconds=1))
    other = Account.objects.create_user("other-access@example.invalid", PASSWORD)
    organization(other)
    assert not access(account).organization_contexts


@pytest.mark.parametrize(
    "change", [{"ended_at": NOW}, {"valid_until": NOW}, {"valid_from": NOW + timedelta(seconds=1)}]
)
def test_ended_or_not_current_grant_disappears_without_cached_rights(account, change):
    row = grant(account)
    policy = policy_for(row)
    assert "identity.recovery.review" in access(account, policy).personal_capabilities
    if "ended_at" in change:
        change = {**change, "ended_by": account, "end_reason": "Retirada sintética"}
    Grant.objects.filter(pk=row.pk).update(**change)
    assert "identity.recovery.review" not in access(account, policy).personal_capabilities


def test_delegation_requires_all_ancestors_and_drops_after_root_revocation(account):
    owner = Account.objects.create_user("root-access@example.invalid", PASSWORD)
    root = grant(owner)
    child = grant(account, source="delegation", granted_by=owner, parent_grant=root)
    policy = policy_for(root)
    assert "identity.recovery.review" in access(account, policy).personal_capabilities
    Grant.objects.filter(pk=root.pk).update(
        ended_at=NOW, ended_by=owner, end_reason="Retirada sintética"
    )
    assert "identity.recovery.review" not in access(account, policy).personal_capabilities
    assert child.parent_grant_id == root.pk


def test_missing_or_cyclic_academic_graph_denies_only_its_grants(account):
    verification(account)
    scope = AcademicScope.objects.first()
    row = grant(
        account, "academics.verification.review", scope_kind="academic", academic_scope=scope
    )
    policy = policy_for(row)
    assert "academics.verification.review" in access(account, policy).personal_capabilities
    child = AcademicScope.objects.create(
        institution=scope.institution, parent=scope, name="Ciclo sintético", kind="faculty"
    )
    AcademicScope.objects.filter(pk=scope.pk).update(parent=child)
    state = access(account, policy)
    assert "academics.verification.review" not in state.personal_capabilities
    assert "directory.read" in state.personal_capabilities


def test_recovery_specific_trust_does_not_trust_an_unrelated_root(account):
    unrelated = grant(account, "organizations.verification.review")
    policy = AccessProjectionPolicy(
        recovery_root_ids=frozenset({unrelated.pk}),
        configured_conditions=frozenset({Condition.RECOVERY_PROTOCOL}),
    )
    assert "organizations.verification.review" not in access(account, policy).personal_capabilities
    recovery = grant(account)
    general_only = AccessProjectionPolicy(
        trusted_root_ids=frozenset({recovery.pk}),
        configured_conditions=frozenset({Condition.RECOVERY_PROTOCOL}),
    )
    assert "identity.recovery.review" not in access(account, general_only).personal_capabilities
    policy = replace(policy, recovery_root_ids=frozenset({unrelated.pk, recovery.pk}))
    assert "identity.recovery.review" in access(account, policy).personal_capabilities
    assert "organizations.verification.review" not in access(account, policy).personal_capabilities


def test_inactive_account_or_missing_session_cannot_query_rights(account):
    Account.objects.filter(pk=account.pk).update(is_active=False)
    with pytest.raises(SessionRequired):
        access(account)
    with pytest.raises(SessionRequired):
        current_access_state(
            gateway=Gateway(None), policy=AccessProjectionPolicy(), operation=context()
        )


def test_audit_type_and_policy_references_only_open_their_own_faculties(account):
    row = grant(account, "audit.read")
    policy = policy_for(row)
    assert "audit.read" not in access(account, policy).personal_capabilities
    assert (
        "audit.read"
        in access(
            account, replace(policy, allowed_audit_types=frozenset({"access.bootstrap.create"}))
        ).personal_capabilities
    )
