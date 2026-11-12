"""Retiradas y vencimientos observados tras esperar bloqueos reales de PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from queue import Queue
from threading import Event
from time import monotonic

import pytest
from django.db import connection, connections, transaction
from django.test import Client

from application.identity.sessions import SessionRequired
from core.clock import FixedClock
from core.correlation import OperationContext
from modules.academics.models import AcademicScope, PersonalVerification
from modules.access.models import Capability, Grant
from modules.identity.models import Account
from modules.moderation.models import Decision, Measure, Report, Restriction
from modules.opportunities.models import Opportunity
from modules.organizations.models import Organization, OrganizationVerification, Representation

from .test_access_state_postgresql import access, grant, organization, policy_for, verification
from .test_password_reset import NOW, PASSWORD

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def account():
    return Account.objects.create_user("concurrent-access@example.invalid", PASSWORD)


def restrict(account):
    opportunity = Opportunity.objects.create(
        owner_account=account,
        author=account,
        title="Contenido sintético",
        description="Descripción sintética",
        area="Pruebas",
        responsible_label="Responsable sintético",
    )
    report = Report.objects.create(
        opportunity=opportunity, reported_by=account, reason="PRIVATE-SYNTHETIC-REPORT"
    )
    decision = Decision.objects.create(
        report=report,
        decided_by=account,
        outcome="violation",
        reason="PRIVATE-SYNTHETIC-DECISION",
        content_action="none",
    )
    measure = Measure.objects.create(
        account=account,
        source_decision=decision,
        kind="ban",
        starts_at=NOW - timedelta(minutes=5),
        note="PRIVATE-SYNTHETIC-MEASURE",
    )
    capability, _ = Capability.objects.get_or_create(
        code="directory.read", defaults={"description": "Capacidad sintética"}
    )
    Restriction.objects.create(measure=measure, capability=capability, context_kind="personal")
    return measure


def test_persistent_restrictions_filter_rights_without_blocking_own_state_or_leaking_reasons(
    account,
):
    verification(account)
    organization(account)
    measure = restrict(account)
    state = access(account)
    assert "directory.read" not in state.personal_capabilities
    assert "directory.read" in state.organization_contexts[0].capabilities
    assert "moderation.request_review" in state.personal_capabilities
    assert state.restriction_summary and "PRIVATE" not in str(state)
    Measure.objects.filter(pk=measure.pk).update(revoked_at=NOW, revoked_by=account)
    state = access(account)
    assert "directory.read" in state.personal_capabilities and not state.restriction_summary


def session():
    with connection.cursor() as cursor:
        cursor.execute("SET lock_timeout='12s'")
        cursor.execute("SET statement_timeout='20s'")
        cursor.execute("SELECT pg_backend_pid()")
        return cursor.fetchone()[0]


def observe_wait(pid):
    blockers = []
    deadline = monotonic() + 8
    while monotonic() < deadline:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_blocking_pids(%s)", [pid])
            blockers = cursor.fetchone()[0]
        if blockers:
            break
        Event().wait(0.01)
    assert blockers


@pytest.mark.parametrize(
    "mode",
    [
        "backing",
        "representation",
        "organization-backing",
        "grant",
        "ancestor",
        "expiry",
        "inactive",
        "scope-cycle",
        "measure-expiry",
    ],
)
def test_real_locks_reread_changes_and_compute_time_after_wait(account, mode):
    personal = verification(account)
    entity, backing, representation = organization(account)
    row = grant(account)
    policy = policy_for(row)
    actor_owner = account
    expected_code = "identity.recovery.review"
    if mode == "ancestor":
        actor_owner = Account.objects.create_user("ancestor-access@example.invalid", PASSWORD)
        root = grant(actor_owner)
        Grant.objects.filter(pk=row.pk).update(
            source="delegation", parent_grant=root, granted_by=actor_owner
        )
        row = root
        policy = policy_for(root)
    if mode == "expiry":
        Grant.objects.filter(pk=row.pk).update(valid_until=NOW + timedelta(seconds=1))
    if mode == "scope-cycle":
        scope = AcademicScope.objects.get(pk=personal.academic_scope_id)
        child = AcademicScope.objects.create(
            institution=scope.institution, parent=scope, name="Hijo sintético", kind="faculty"
        )
        academic = grant(
            account, "academics.verification.review", scope_kind="academic", academic_scope=scope
        )
        policy = policy_for(academic)
        expected_code = "academics.verification.review"
    if mode == "measure-expiry":
        measure = restrict(account)
        Measure.objects.filter(pk=measure.pk).update(ends_at=NOW + timedelta(seconds=1))
    held, release = Event(), Event()
    pids = Queue()

    class Clock:
        instant = NOW

        def now(self):
            return self.instant

    clock = Clock()

    def first():
        try:
            with transaction.atomic():
                pid = session()
                if mode in ("backing", "inactive"):
                    Account.objects.select_for_update().get(pk=account.pk)
                    if mode == "backing":
                        PersonalVerification.objects.filter(pk=personal.pk).update(
                            status="withdrawn"
                        )
                    else:
                        Account.objects.filter(pk=account.pk).update(is_active=False)
                elif mode == "representation":
                    Organization.objects.select_for_update().get(pk=entity.pk)
                    Representation.objects.filter(pk=representation.pk).update(
                        revoked_at=NOW,
                        revoked_by=account,
                        revocation_reason="Retirada sintética concurrente",
                    )
                elif mode == "organization-backing":
                    OrganizationVerification.objects.select_for_update().get(pk=backing.pk)
                    OrganizationVerification.objects.filter(pk=backing.pk).update(
                        status="withdrawn"
                    )
                elif mode in ("grant", "ancestor", "expiry"):
                    Grant.objects.select_for_update().get(pk=row.pk)
                    if mode != "expiry":
                        Grant.objects.filter(pk=row.pk).update(
                            ended_at=NOW,
                            ended_by=actor_owner,
                            end_reason="Retirada sintética concurrente",
                        )
                elif mode == "scope-cycle":
                    AcademicScope.objects.select_for_update().get(pk=scope.pk)
                    AcademicScope.objects.filter(pk=scope.pk).update(parent=child)
                elif mode == "measure-expiry":
                    Measure.objects.select_for_update().get(pk=measure.pk)
                held.set()
                assert release.wait(10)
            return pid
        finally:
            connections.close_all()

    def second():
        try:
            assert held.wait(8)
            pids.put(session())
            try:
                return access(account, policy, OperationContext.start(clock=clock))
            except SessionRequired:
                return None
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(first), pool.submit(second)
        pid = pids.get(timeout=10)
        try:
            observe_wait(pid)
            if mode in ("expiry", "measure-expiry"):
                clock.instant = NOW + timedelta(seconds=1)
        finally:
            release.set()
        assert a.result(timeout=15) != pid
        result = b.result(timeout=15)
    if mode == "inactive":
        assert result is None
    elif mode == "backing":
        assert not result.personal_verified and "directory.read" not in result.personal_capabilities
    elif mode == "representation":
        assert not result.organization_contexts
    elif mode == "organization-backing":
        assert not result.organization_contexts[0].capabilities
    elif mode == "measure-expiry":
        assert "directory.read" in result.personal_capabilities and not result.restriction_summary
    else:
        assert expected_code not in result.personal_capabilities


def test_native_session_hash_is_rechecked_after_account_lock_wait(account, settings, monkeypatch):
    settings.ACCESS_TRUSTED_ROOT_IDS = []
    settings.ACCESS_POLICY_REFERENCES = "{}"
    settings.ACCESS_ALLOWED_AUDIT_TYPES = []
    monkeypatch.setattr("api.context.SystemClock", lambda: FixedClock(NOW))
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(account)
    held, release = Event(), Event()
    pids = Queue()

    def first():
        try:
            with transaction.atomic():
                pid = session()
                changed = Account.objects.select_for_update().get(pk=account.pk)
                changed.set_password("Changed#Synthetic-Access71")
                changed.save(update_fields=("password",))
                held.set()
                assert release.wait(10)
            return pid
        finally:
            connections.close_all()

    def second():
        try:
            assert held.wait(8)
            pids.put(session())
            return browser.get("/api/v1/me/access/")
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(first), pool.submit(second)
        pid = pids.get(timeout=10)
        try:
            observe_wait(pid)
        finally:
            release.set()
        assert a.result(timeout=15) != pid
        response = b.result(timeout=15)
    assert response.status_code == 403 and response.json()["code"] == "AUTH_REQUIRED"
