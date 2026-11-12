"""API011: orientación pura, ámbitos y condiciones sin convertir el JSON en permiso."""

from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest

from config.access_state import access_projection_policy
from modules.access.contracts import (
    AccessFacts,
    ActorFacts,
    CapabilityFacts,
    Condition,
    GrantFacts,
    GrantSource,
    RepresentationFacts,
    RestrictionContext,
    RestrictionFacts,
    Scope,
)
from modules.access.contracts.projection import AccessStateUnavailable
from modules.access.projection import project_access_state
from modules.identity.contracts.recovery import PROCEDURE
from modules.organizations.contracts.access import OwnRepresentation

from .test_password_reset import NOW


def actor(verified=False):
    return ActorFacts(uuid4(), True, verified)


def organization(person, verified=True, created_at=NOW):
    row = OwnRepresentation(uuid4(), uuid4(), "Organización sintética", created_at, verified)
    fact = RepresentationFacts(person.account_id, row.organization_id, verified, created_at)
    return row, fact


def project(person, facts=AccessFacts(), rows=()):
    return project_access_state(actor=person, facts=facts, representations=rows, now=NOW)


def government(person, code="identity.recovery.review"):
    grant = GrantFacts(
        uuid4(),
        person.account_id,
        code,
        Scope(),
        person.account_id,
        GrantSource.BOOTSTRAP,
        NOW - timedelta(days=1),
    )
    return AccessFacts(
        capabilities=(CapabilityFacts(code, True),),
        grants=(grant,),
        trusted_root_ids=frozenset({grant.id}),
        configured_conditions=frozenset({Condition.RECOVERY_PROTOCOL}),
    )


def test_unverified_person_can_complete_profile_and_consult_own_measures():
    result = project(actor())
    assert not result.personal_verified and not result.organization_contexts
    assert set(result.personal_capabilities) == {
        "profiles.self.manage",
        "moderation.measure.self.read",
        "moderation.request_review",
    }


def test_verified_person_has_intrinsic_rights_without_a_grant_or_profile_completeness():
    result = project(actor(True))
    assert result.personal_verified
    assert "directory.read" in result.personal_capabilities
    assert "moderation.report" in result.personal_capabilities
    assert "opportunities.manage.read" in result.personal_capabilities
    assert "publications.publish" in result.personal_capabilities
    assert "opportunities.publish" not in result.personal_capabilities
    assert "directory.researcher_filter" not in result.personal_capabilities
    assert "identity.confirmation_sample.prepare" not in result.personal_capabilities
    assert "profiles.contact.read" not in result.personal_capabilities


@pytest.mark.parametrize("verified", [False, True])
def test_organizational_representation_does_not_verify_its_representative(verified):
    person = actor()
    row, fact = organization(person, verified)
    result = project(person, AccessFacts(representations=(fact,)), (row,))
    assert not result.personal_verified and "directory.read" not in result.personal_capabilities
    assert len(result.organization_contexts) == 1
    assert ("directory.read" in result.organization_contexts[0].capabilities) is verified
    assert ("organizations.manage" in result.organization_contexts[0].capabilities) is verified
    assert "profiles.self.manage" not in result.organization_contexts[0].capabilities


def test_future_representation_is_not_a_current_context():
    person = actor()
    row, fact = organization(person, created_at=NOW + timedelta(seconds=1))
    assert project(person, AccessFacts(representations=(fact,)), (row,)).organization_contexts == ()


@pytest.mark.parametrize("context", list(RestrictionContext))
def test_restrictions_affect_only_exact_action_and_context_and_summary_is_safe(context):
    person = actor(True)
    row, fact = organization(person)
    restriction = RestrictionFacts(person.account_id, "directory.read", context, NOW)
    facts = AccessFacts(representations=(fact,), restrictions=(restriction,))
    result = project(person, facts, (row,))
    assert ("directory.read" in result.personal_capabilities) is (
        context is RestrictionContext.ORGANIZATION
    )
    assert ("directory.read" in result.organization_contexts[0].capabilities) is (
        context is RestrictionContext.PERSONAL
    )
    assert "profiles.self.manage" in result.personal_capabilities
    assert "moderation.request_review" in result.personal_capabilities
    assert len(result.restriction_summary) == 1
    assert "directory.read" not in result.restriction_summary[0]


@pytest.mark.parametrize(
    "change",
    [
        {"starts_at": NOW + timedelta(seconds=1)},
        {"ends_at": NOW},
        {"revoked_at": NOW},
        {"is_ban": False},
    ],
)
def test_inactive_or_warning_measures_do_not_remove_rights(change):
    person = actor(True)
    restriction = RestrictionFacts(
        person.account_id, "directory.read", RestrictionContext.PERSONAL, NOW - timedelta(days=1)
    )
    result = project(person, AccessFacts(restrictions=(replace(restriction, **change),)))
    assert "directory.read" in result.personal_capabilities and not result.restriction_summary


def test_recovery_capability_uses_a_live_trusted_chain_and_configured_procedure():
    person = actor()
    facts = government(person)
    assert "identity.recovery.review" in project(person, facts).personal_capabilities
    for change in (
        {"trusted_root_ids": frozenset()},
        {"configured_conditions": frozenset()},
        {"grants": (replace(facts.grants[0], ended_at=NOW),)},
    ):
        assert (
            "identity.recovery.review"
            not in project(person, replace(facts, **change)).personal_capabilities
        )


def test_technical_privileges_without_grants_do_not_create_government_capabilities():
    result = project(replace(actor(), is_staff=True, is_superuser=True))
    assert "identity.recovery.review" not in result.personal_capabilities
    assert "moderation.review" not in result.personal_capabilities


def test_audit_capability_needs_an_explicit_type_allowlist():
    person = actor()
    facts = government(person, "audit.read")
    assert "audit.read" not in project(person, facts).personal_capabilities
    facts = replace(facts, allowed_audit_types=frozenset({"access.bootstrap.create"}))
    assert "audit.read" in project(person, facts).personal_capabilities


def test_missing_policy_only_omits_its_affected_actions():
    person = actor(True)
    facts = AccessFacts(configured_conditions=frozenset({Condition.OPPORTUNITY_CALENDAR}))
    result = project(person, facts)
    assert "opportunities.publish" in result.personal_capabilities
    assert "opportunities.extend" in result.personal_capabilities
    assert "publications.mutate" not in result.personal_capabilities
    assert "directory.read" in result.personal_capabilities


def test_response_limit_does_not_silently_discard_a_current_context():
    person = actor()
    pairs = tuple(organization(person) for _ in range(101))
    facts = AccessFacts(representations=tuple(pair[1] for pair in pairs))
    with pytest.raises(AccessStateUnavailable) as error:
        project(person, facts, tuple(pair[0] for pair in pairs))
    assert error.value.code == "SERVICE_UNAVAILABLE"


@pytest.mark.parametrize(
    "name,value",
    [
        ("ACCESS_TRUSTED_ROOT_IDS", "invalid"),
        ("ACCESS_TRUSTED_ROOT_IDS", ["bad-uuid"]),
        ("ACCESS_POLICY_REFERENCES", "[]"),
        ("ACCESS_POLICY_REFERENCES", '{"unknown":"approved"}'),
        ("ACCESS_POLICY_REFERENCES", '{"RF45_publication_mutation":""}'),
        ("ACCESS_POLICY_REFERENCES", '{"PB02_Q13_recovery_protocol":"arbitrary"}'),
        (
            "ACCESS_POLICY_REFERENCES",
            '{"RF45_publication_mutation":"a","RF45_publication_mutation":"b"}',
        ),
        ("ACCESS_ALLOWED_AUDIT_TYPES", ["private address@example.invalid"]),
        ("ACCESS_ALLOWED_AUDIT_TYPES", "not-list"),
    ],
)
def test_configuration_is_closed_and_never_comes_from_the_client(settings, name, value):
    settings.ACCESS_TRUSTED_ROOT_IDS = []
    settings.ACCESS_POLICY_REFERENCES = "{}"
    settings.ACCESS_ALLOWED_AUDIT_TYPES = []
    setattr(settings, name, value)
    with pytest.raises(AccessStateUnavailable):
        access_projection_policy()


def test_configuration_reuses_recovery_procedure_without_trusting_its_roots_for_other_actions(
    settings,
):
    root = uuid4()
    settings.ACCESS_TRUSTED_ROOT_IDS = []
    settings.ACCESS_POLICY_REFERENCES = "{}"
    settings.ACCESS_ALLOWED_AUDIT_TYPES = []
    settings.RECOVERY_PROCEDURE = PROCEDURE
    settings.RECOVERY_TRUSTED_ROOT_IDS = [str(root)]
    policy = access_projection_policy()
    assert not policy.trusted_root_ids and policy.recovery_root_ids == frozenset({root})
    assert Condition.RECOVERY_PROTOCOL in policy.configured_conditions
    settings.RECOVERY_PROCEDURE = "unrecognized-protocol"
    policy = access_projection_policy()
    assert (
        not policy.recovery_root_ids
        and Condition.RECOVERY_PROTOCOL not in policy.configured_conditions
    )
