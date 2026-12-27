"""SP03-T12, SP08-T05 y SP16-T04: carreras reales entre transacciones de PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep
from uuid import uuid4

import pytest
from django.db import connection, connections, transaction

from api.tests.business import configure, session
from application import academics, moderation, opportunities, organizations
from application.authority import load_authority
from core.problems import Problem
from modules.academics.models import AcademicScope, Institution, PersonalVerification
from modules.access.commands.grants import sync_capabilities
from modules.access.models import Grant
from modules.identity.models import Account
from modules.moderation.models import Decision, Measure, Report
from modules.notifications.models import Notice
from modules.opportunities.models import LifecycleEvent, Opportunity
from modules.organizations.models import Organization, OrganizationVerification, Representation

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]
CONTENT = {
    "title": "Concurrente",
    "description": "Sintética",
    "area": "Ensayo",
    "responsible_label": "Responsable",
    "needs": [{"description": "Necesidad", "discipline_id": None}],
    "funding": None,
    "public_contacts": [{"kind": "email", "value": "a@example.org", "label": None}],
}


def account(name):
    return Account.objects.create_user(
        f"{name}-{uuid4().hex[:8]}@example.invalid", "Sintetica#2026-x"
    )


@pytest.fixture
def entity(settings):
    configure(settings)
    sync_capabilities()
    first, second = account("primera"), account("segunda")
    organization = Organization.objects.create(name="Entidad", kind="private", created_by=first)
    OrganizationVerification.objects.create(
        organization=organization,
        requested_by=first,
        status="approved",
        decided_by=first,
        decided_at="2026-01-01T00:00:00Z",
        decision_reason="Sintética",
    )
    rows = [
        Representation.objects.create(organization=organization, account=item, granted_by=first)
        for item in (first, second)
    ]
    return first, second, organization, rows


def blocked(pid):
    limit = monotonic() + 8
    while monotonic() < limit:
        with connection.cursor() as cursor:
            cursor.execute("SELECT cardinality(pg_blocking_pids(%s)) > 0", [pid])
            if cursor.fetchone()[0]:
                return True
        sleep(0.02)
    return False


def race(first, second):
    """`first` queda sin confirmar hasta observar a `second` bloqueada en el servidor."""
    held, release, pids = Event(), Event(), []

    def one():
        try:
            with transaction.atomic():
                result = first()
                held.set()
                assert release.wait(10)
            return result
        finally:
            held.set()
            connections.close_all()

    def two():
        try:
            assert held.wait(8)
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                pids.append(cursor.fetchone()[0])
            try:
                return second()
            except Problem as problem:
                return problem.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(one), pool.submit(two)
        try:
            limit = monotonic() + 8
            while not pids and monotonic() < limit:
                sleep(0.01)
            assert blocked(pids[0]), "La segunda operación no esperó a la primera."
        finally:
            release.set()
        return a.result(timeout=15), b.result(timeout=15)


def test_revocation_confirmed_first_denies_a_waiting_publication(entity):
    first, second, organization, rows = entity
    _, outcome = race(
        lambda: organizations.revoke(
            session(first),
            organization_id=organization.pk,
            representation_id=rows[1].pk,
            reason="Relevo",
        ),
        lambda: opportunities.publish(session(second), organization_id=organization.pk, **CONTENT),
    )
    assert outcome == "FORBIDDEN"
    assert not Opportunity.objects.exists() and not Notice.objects.exists()


def test_publication_confirmed_first_survives_the_later_revocation(entity):
    first, second, organization, rows = entity
    published, revoked = race(
        lambda: opportunities.publish(session(second), organization_id=organization.pk, **CONTENT),
        lambda: organizations.revoke(
            session(first),
            organization_id=organization.pk,
            representation_id=rows[1].pk,
            reason="Relevo",
        ),
    )
    assert revoked["revoked_at"] is not None
    row = Opportunity.objects.get(pk=published["id"])
    assert row.owner_organization_id == organization.pk and row.lifecycle == "active"


def test_two_representatives_cannot_leave_the_entity_empty(entity):
    first, second, organization, rows = entity

    def leave(actor, row):
        return organizations.revoke(
            session(actor),
            organization_id=organization.pk,
            representation_id=row.pk,
            reason="Salida",
        )

    _, outcome = race(lambda: leave(first, rows[0]), lambda: leave(second, rows[1]))
    assert outcome == "STATE_CONFLICT"
    assert Representation.objects.filter(revoked_at__isnull=True).count() == 1


def test_simultaneous_edits_keep_only_the_current_version(entity):
    first, second, organization, _ = entity
    row = opportunities.publish(session(first), organization_id=organization.pk, **CONTENT)

    def edit(actor, title):
        return opportunities.edit(
            session(actor),
            organization_id=organization.pk,
            opportunity_id=row["id"],
            expected_version=1,
            title=title,
        )

    _, outcome = race(lambda: edit(first, "Primera"), lambda: edit(second, "Segunda"))
    assert outcome == "VERSION_CONFLICT"
    stored = Opportunity.objects.get()
    assert (stored.title, stored.row_version) == ("Primera", 2)


def test_ban_confirmed_first_denies_a_waiting_publication(entity):
    first, second, organization, _ = entity
    reporter = account("reporta")
    admin = account("modera")
    root = Grant.objects.create(
        account=admin,
        capability_id="moderation.review",
        scope_kind="global",
        granted_by=admin,
        source="bootstrap",
    )
    from django.conf import settings

    settings.ACCESS_TRUSTED_ROOT_IDS = [str(root.pk)]
    row = opportunities.publish(session(first), organization_id=organization.pk, **CONTENT)
    report = Report.objects.create(
        opportunity_id=row["id"], reported_by=reporter, reason="Sintético"
    )
    measure = {
        "kind": "ban",
        "account_id": first.pk,
        "note": None,
        "ends_at": None,
        "restrictions": [{"capability_code": "opportunities.publish", "context_kind": "both"}],
    }
    decision = dict(
        report_id=report.pk,
        outcome="violation",
        reason="Sintética",
        content_action="hide",
        measures=[measure],
    )
    _, outcome = race(
        lambda: moderation.decide_report(session(admin), **decision),
        lambda: opportunities.publish(session(first), organization_id=organization.pk, **CONTENT),
    )
    assert outcome == "FORBIDDEN" and Opportunity.objects.count() == 1
    with pytest.raises(Problem) as error:
        moderation.decide_report(session(admin), **decision)
    assert error.value.code == "STATE_CONFLICT"
    assert Decision.objects.count() == Measure.objects.count() == 1


def test_two_reviewers_resolve_a_verification_once(entity, settings):
    person = account("solicita")
    institution = Institution.objects.create(name="Sintética", kind="university", origin="curated")
    scope = AcademicScope.objects.create(institution=institution, name="Raíz", kind="institution")
    reviewers = [account("revisa-a"), account("revisa-b")]
    roots = [
        Grant.objects.create(
            account=item,
            capability_id="academics.verification.review",
            scope_kind="academic",
            academic_scope=scope,
            granted_by=item,
            source="bootstrap",
        )
        for item in reviewers
    ]
    settings.ACCESS_TRUSTED_ROOT_IDS = [str(row.pk) for row in roots]
    row = academics.request_verification(
        session(person), academic_scope_id=scope.pk, evidence_reference="Sintética"
    )

    def decide(actor, decision):
        return academics.decide_verification(
            session(actor), verification_id=row["id"], decision=decision, reason="Sintética"
        )

    _, outcome = race(
        lambda: decide(reviewers[0], "approved"), lambda: decide(reviewers[1], "rejected")
    )
    assert outcome == "STATE_CONFLICT"
    assert PersonalVerification.objects.get().status == "approved"


def test_failure_after_writing_reverts_content_history_and_notice(entity, monkeypatch):
    first, _, organization, _ = entity

    def fail(*args, **kwargs):
        raise RuntimeError("Fallo sintético previo al commit")

    monkeypatch.setattr("application.authority.append_event", fail)
    with pytest.raises(RuntimeError):
        opportunities.publish(session(first), organization_id=organization.pk, **CONTENT)
    assert not (
        Opportunity.objects.exists() or LifecycleEvent.objects.exists() or Notice.objects.exists()
    )


def test_locked_authority_requires_an_explicit_transaction(entity):
    with pytest.raises(RuntimeError):
        load_authority(session(entity[0]), lock=True)
