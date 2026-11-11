"""Recuperación manual real: permisos, revocación, entrega única y atomicidad."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from io import StringIO
from queue import Queue
from threading import Event
from time import monotonic
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from django.core import mail
from django.core.management import call_command
from django.db import connection, connections, transaction
from django.test import Client

from application.identity import recovery as service
from application.identity.password_reset import consume_password_reset
from core.clock import FixedClock
from core.correlation import OperationContext
from modules.access.models import Capability, Grant
from modules.audit.models import AuditEvent
from modules.identity.commands import recovery as owner
from modules.identity.contracts.recovery import PROCEDURE, RecoveryFailure, RecoveryProtocol
from modules.identity.models import Account, EmailChallenge, RecoveryRequest
from modules.identity.selectors.recovery import get_recovery
from modules.notifications.models import OutboxMessage

from .test_password_reset import NEW_PASSWORD, NOW, PASSWORD, SECRET, signer
from .test_password_reset_postgresql import token_for
from .test_recovery import INPUT, REASON

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]


def context(now=NOW):
    return OperationContext.start(clock=FixedClock(now))


def create_reviewer():
    account = Account.objects.create_user("reviewer@example.invalid", PASSWORD)
    capability = Capability.objects.create(
        code="identity.recovery.review", description="Revisión sintética", is_delegable=True
    )
    root = Grant.objects.create(
        account=account,
        capability=capability,
        scope_kind="global",
        source="bootstrap",
        granted_by=account,
        valid_from=NOW - timedelta(days=1),
    )
    return account, root, RecoveryProtocol(PROCEDURE, frozenset({root.pk}))


def submit(**kwargs):
    return service.submit_recovery(**{**INPUT, "operation": context(), **kwargs})


def snapshot():
    return tuple(
        tuple(model.objects.order_by("pk").values())
        for model in (Account, RecoveryRequest, EmailChallenge, OutboxMessage, AuditEvent, Grant)
    )


def make_source():
    target = Account.objects.create_user(INPUT["claimed_email"], PASSWORD)
    reviewer, root, protocol = create_reviewer()
    submit()
    record = RecoveryRequest.objects.get()
    return target, reviewer, root, protocol, record


@pytest.fixture
def source():
    return make_source()


def arguments(source):
    return dict(
        reviewer_id=source[1].pk, request_id=source[4].pk, protocol=source[3], operation=context()
    )


def decide(source, **kwargs):
    return service.decide_recovery(
        **{
            **arguments(source),
            "decision": "approved",
            "reason": REASON,
            "signer": signer(),
            **kwargs,
        }
    )


def test_intake_is_private_unresolved_and_never_changes_account_or_sends_mail():
    target = Account.objects.create_user(INPUT["claimed_email"], PASSWORD)
    before = tuple(Account.objects.values())
    existing = submit()
    missing = submit(claimed_email="unknown@example.invalid")
    assert existing == missing == service.RECOVERY_MESSAGE
    assert tuple(Account.objects.values()) == before
    assert not OutboxMessage.objects.exists() and not EmailChallenge.objects.exists()
    for row in RecoveryRequest.objects.all():
        assert row.account_id is None and row.status == "pending"
        assert row.decided_at is None and row.decided_by_id is None
    for event in AuditEvent.objects.all():
        assert event.actor_account_id is None
        assert target.email not in str(event.__dict__)
        assert INPUT["statement"] not in str(event.__dict__)


def test_authorized_queue_is_private_paginated_and_detail_is_minimal(source):
    submit(statement="Otro caso sintético.")
    page = service.review_queue(
        **{k: v for k, v in arguments(source).items() if k != "request_id"}, page=1, page_size=1
    )
    assert page.count == 2 and len(page.results) == 1 and page.page_size == 1
    detail = service.review_detail(**arguments(source))
    assert detail.account_id is None and detail.reply_contact == INPUT["reply_contact"]


@pytest.mark.parametrize(
    "mode",
    [
        "ordinary",
        "staff",
        "superuser",
        "untrusted",
        "ended",
        "future",
        "expired",
        "inactive",
        "no-protocol",
        "wrong-capability",
    ],
)
def test_review_requires_current_specific_authority_and_procedure(source, mode):
    target, reviewer, root, protocol, record = source
    if mode in ("ordinary", "staff", "superuser"):
        Grant.objects.all().delete()
        Account.objects.filter(pk=reviewer.pk).update(
            is_staff=mode != "ordinary", is_superuser=mode == "superuser"
        )
    if mode == "untrusted":
        protocol = replace(protocol, trusted_root_ids=frozenset())
    if mode == "ended":
        Grant.objects.filter(pk=root.pk).update(
            ended_at=NOW, ended_by=reviewer, end_reason="Fin sintético"
        )
    if mode == "future":
        Grant.objects.filter(pk=root.pk).update(valid_from=NOW + timedelta(seconds=1))
    if mode == "expired":
        Grant.objects.filter(pk=root.pk).update(valid_until=NOW)
    if mode == "inactive":
        Account.objects.filter(pk=reviewer.pk).update(is_active=False)
    if mode == "no-protocol":
        protocol = replace(protocol, reference="")
    if mode == "wrong-capability":
        other = Capability.objects.create(code="audit.read", description="Otra capacidad")
        Grant.objects.filter(pk=root.pk).update(capability=other)
    before = snapshot()
    for function, args in [
        (service.review_queue, {k: v for k, v in arguments(source).items() if k != "request_id"}),
        (service.review_detail, arguments(source)),
    ]:
        with pytest.raises(RecoveryFailure) as error:
            function(**{**args, "protocol": protocol})
        assert error.value.code == (
            "POLICY_NOT_CONFIGURED" if mode == "no-protocol" else "FORBIDDEN"
        )
    with pytest.raises(RecoveryFailure):
        decide(source, protocol=protocol)
    assert snapshot() == before


def test_delegated_reviewer_requires_complete_live_chain(source):
    child = Account.objects.create_user("delegate@example.invalid", PASSWORD)
    grant = Grant.objects.create(
        account=child,
        capability=source[2].capability,
        scope_kind="global",
        source="delegation",
        granted_by=source[1],
        parent_grant=source[2],
        valid_from=NOW,
    )
    assert (
        service.review_detail(**{**arguments(source), "reviewer_id": child.pk}).id == source[4].pk
    )
    Grant.objects.filter(pk=source[2].pk).update(
        ended_at=NOW, ended_by=source[1], end_reason="Retirada sintética"
    )
    with pytest.raises(RecoveryFailure):
        decide(source, reviewer_id=child.pk)
    assert grant.parent_grant_id == source[2].pk and not OutboxMessage.objects.exists()


def test_approval_replaces_destination_revokes_credentials_and_produces_only_one_intention(source):
    target = source[0]
    old_session = Client()
    old_session.force_login(target)
    reviewer_session = Client()
    reviewer_session.force_login(source[1])
    old_challenges = [
        EmailChallenge.objects.create(
            account=target,
            purpose=purpose,
            email_snapshot=target.email,
            key_version="v1",
            created_at=NOW,
            expires_at=NOW + timedelta(hours=1),
        )
        for purpose in ("email_confirmation", "password_reset")
    ]
    old_token = token_for(old_challenges[1])
    result = decide(source)
    target.refresh_from_db()
    assert result.status == "approved" and result.account_id == target.pk
    assert result.decided_by == source[1].pk and result.decision_reason == f"[{PROCEDURE}] {REASON}"
    assert target.email == INPUT["reply_contact"] and not target.check_password(PASSWORD)
    assert not target.is_staff and not target.is_superuser and target.is_active
    assert old_session.get("/api/v1/me/").status_code == 403
    assert reviewer_session.get("/api/v1/me/").status_code == 200
    for challenge in old_challenges:
        challenge.refresh_from_db()
        assert challenge.invalidated_at == NOW
    outbox = OutboxMessage.objects.get()
    assert outbox.destination == target.email and outbox.recipient_account_id == target.pk
    fresh = EmailChallenge.objects.get(purpose="password_reset", invalidated_at__isnull=True)
    assert outbox.payload == {"challenge_id": str(fresh.pk)}
    assert fresh.expires_at == NOW + timedelta(minutes=30)
    from modules.identity.contracts.password_reset import InvalidPasswordReset

    with pytest.raises(InvalidPasswordReset):
        consume_password_reset(
            token=old_token, new_password=NEW_PASSWORD, signer=signer(), operation=context()
        )
    token = token_for(fresh)
    consume_password_reset(
        token=token, new_password=NEW_PASSWORD, signer=signer(), operation=context()
    )
    target.refresh_from_db()
    assert target.check_password(NEW_PASSWORD)
    with pytest.raises(InvalidPasswordReset):
        consume_password_reset(
            token=token, new_password=NEW_PASSWORD, signer=signer(), operation=context()
        )
    assert not EmailChallenge.objects.filter(
        purpose="email_confirmation", consumed_at__isnull=False
    ).exists()
    for event in AuditEvent.objects.all():
        assert REASON not in str(event.__dict__) and INPUT["reply_contact"] not in str(
            event.__dict__
        )


def test_rejection_records_reason_but_does_not_touch_credentials_or_resolve_claim(source):
    before = tuple(Account.objects.order_by("pk").values())
    result = decide(source, decision="rejected", signer=None)
    assert result.status == "rejected" and result.account_id is None and result.decided_at == NOW
    assert tuple(Account.objects.order_by("pk").values()) == before
    assert not EmailChallenge.objects.exists() and not OutboxMessage.objects.exists()


@pytest.mark.parametrize("first", ["approved", "rejected"])
def test_terminal_decision_cannot_be_replayed_or_reversed(source, first):
    decide(source, decision=first)
    before = snapshot()
    for decision in ("approved", "rejected"):
        with pytest.raises(RecoveryFailure) as error:
            decide(source, decision=decision)
        assert error.value.code == "STATE_CONFLICT"
        assert snapshot() == before


@pytest.mark.parametrize("mode", ["missing", "inactive", "same-email", "occupied-email", "self"])
def test_unrecoverable_claims_never_overwrite_another_identity(source, mode):
    if mode == "missing":
        RecoveryRequest.objects.filter(pk=source[4].pk).update(
            claimed_email="missing@example.invalid"
        )
    if mode == "inactive":
        Account.objects.filter(pk=source[0].pk).update(is_active=False)
    if mode == "same-email":
        RecoveryRequest.objects.filter(pk=source[4].pk).update(reply_contact=source[0].email)
    if mode == "occupied-email":
        Account.objects.create_user(INPUT["reply_contact"], PASSWORD)
    if mode == "self":
        RecoveryRequest.objects.filter(pk=source[4].pk).update(claimed_email=source[1].email)
    before = snapshot()
    with pytest.raises(RecoveryFailure) as error:
        decide(source)
    assert error.value.code == "STATE_CONFLICT" and snapshot() == before


@pytest.mark.parametrize(
    "point", ["destination", "challenge", "outbox", "decision", "audit", "outer"]
)
def test_each_failure_rolls_back_all_owners(source, monkeypatch, point):
    before = snapshot()
    targets = {
        "destination": (owner, "restore_destination"),
        "challenge": (service, "request_password_reset"),
        "outbox": (service, "enqueue_password_reset"),
        "decision": (owner, "record_decision"),
        "audit": (service.audit_commands, "append_event"),
    }
    if point != "outer":
        module, attribute = targets[point]
        original = getattr(module, attribute)

        def fail(**kwargs):
            original(**kwargs)
            raise RuntimeError("Fallo sintético posterior a escritura.")

        monkeypatch.setattr(module, attribute, fail)
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            decide(source)
            if point == "outer":
                raise RuntimeError("Rollback exterior sintético.")
    assert snapshot() == before


def test_intake_and_audit_are_atomic(monkeypatch):
    original = service.audit_commands.append_event

    def fail(**kwargs):
        original(**kwargs)
        raise RuntimeError("Fallo sintético.")

    monkeypatch.setattr(service.audit_commands, "append_event", fail)
    with pytest.raises(RuntimeError):
        submit()
    assert not RecoveryRequest.objects.exists() and not AuditEvent.objects.exists()


def test_delivery_renders_only_after_commit_to_the_attested_new_address(
    source, settings, monkeypatch
):
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = "https://entrepares.example.invalid"
    settings.PASSWORD_RESET_SIGNING_KEYS = {"v1": SECRET}
    settings.PASSWORD_RESET_ACTIVE_KEY_VERSION = "v1"
    settings.PASSWORD_RESET_PUBLIC_ORIGIN = "https://entrepares.example.invalid"
    monkeypatch.setattr(
        "modules.notifications.management.commands.deliver_outbox.SystemClock",
        lambda: FixedClock(NOW),
    )
    decide(source)
    mail.outbox = []
    call_command("deliver_outbox", stdout=StringIO())
    assert len(mail.outbox) == 1 and mail.outbox[0].to == [INPUT["reply_contact"]]
    token_line = next(line for line in mail.outbox[0].body.splitlines() if "#token=" in line)
    token = parse_qs(urlsplit(token_line).fragment)["token"][0]
    consume_password_reset(
        token=token, new_password=NEW_PASSWORD, signer=signer(), operation=context()
    )
    source[0].refresh_from_db()
    assert source[0].check_password(NEW_PASSWORD)


def test_no_account_or_dossier_leak_before_authority(source):
    for request_id in (source[4].pk, uuid4()):
        with pytest.raises(RecoveryFailure) as error:
            service.review_detail(
                **{**arguments(source), "reviewer_id": source[0].pk, "request_id": request_id}
            )
        assert error.value.code == "FORBIDDEN"
    with pytest.raises(RecoveryFailure) as error:
        service.review_detail(**{**arguments(source), "request_id": uuid4()})
    assert error.value.code == "NOT_FOUND"


def test_owner_commands_and_private_locks_require_coordinator_transaction():
    with pytest.raises(RuntimeError):
        owner.create_recovery(**INPUT, operation=context())
    with pytest.raises(RuntimeError):
        get_recovery(request_id=uuid4(), lock=True)


def test_expiry_during_hash_derivation_rolls_back_approval(source, monkeypatch):
    Grant.objects.filter(pk=source[2].pk).update(valid_until=NOW + timedelta(seconds=1))

    class Clock:
        instant = NOW

        def now(self):
            return self.instant

    clock = Clock()
    original = Account.set_password

    def slow_hash(account, value):
        original(account, value)
        clock.instant = NOW + timedelta(seconds=1)

    monkeypatch.setattr(Account, "set_password", slow_hash)
    before = snapshot()
    with pytest.raises(RecoveryFailure) as error:
        decide(source, operation=OperationContext.start(clock=clock))
    assert error.value.code == "FORBIDDEN" and snapshot() == before


def test_recovery_preserves_personal_backing_and_declared_affiliation(source):
    from modules.academics.models import AcademicScope, Institution, PersonalVerification

    institution = Institution.objects.create(
        name="Universidad sintética", kind="university", origin="curated"
    )
    scope = AcademicScope.objects.create(
        name="Ámbito sintético", institution=institution, kind="institution"
    )
    PersonalVerification.objects.create(
        account=source[0],
        method="manual",
        academic_scope=scope,
        status="approved",
        evidence_reference="synthetic-only",
        decided_by=source[1],
        decided_at=NOW,
        decision_reason="Respaldo sintético previo",
    )
    before = list(PersonalVerification.objects.values())
    decide(source)
    assert list(PersonalVerification.objects.values()) == before
    assert AcademicScope.objects.get().institution_id == institution.pk


def test_matching_restriction_is_read_without_bypassing_pending_ban_policy(source, monkeypatch):
    from modules.moderation.contracts.restrictions import RestrictionState

    monkeypatch.setattr(
        service,
        "get_account_restrictions",
        lambda **kwargs: (
            RestrictionState(
                source[1].pk, "identity.recovery.review", "personal", NOW, None, None, True
            ),
        ),
    )
    before = snapshot()
    with pytest.raises(RecoveryFailure) as error:
        decide(source)
    assert error.value.code == "POLICY_NOT_CONFIGURED" and snapshot() == before


@pytest.mark.parametrize(
    "mode",
    [
        "double-approve",
        "approve-reject",
        "first-rollback",
        "revoked-grant",
        "inactive-reviewer",
        "changed-target",
        "changed-contact",
        "expired-wait",
    ],
)
def test_real_locks_serialize_decisions_and_reread_authority(source, mode):
    held, release = Event(), Event()
    pids = Queue()

    class Clock:
        instant = NOW

        def now(self):
            return self.instant

    clock = Clock()
    if mode == "expired-wait":
        Grant.objects.filter(pk=source[2].pk).update(valid_until=NOW + timedelta(seconds=1))

    def session():
        with connection.cursor() as cursor:
            cursor.execute("SET lock_timeout='12s'")
            cursor.execute("SET statement_timeout='20s'")
            cursor.execute("SELECT pg_backend_pid()")
            return cursor.fetchone()[0]

    def first():
        try:
            try:
                with transaction.atomic():
                    pid = session()
                    if mode in ("double-approve", "approve-reject", "first-rollback"):
                        decide(source)
                    elif mode in ("revoked-grant", "expired-wait"):
                        Grant.objects.select_for_update().get(pk=source[2].pk)
                        if mode == "revoked-grant":
                            Grant.objects.filter(pk=source[2].pk).update(
                                ended_at=NOW,
                                ended_by=source[1],
                                end_reason="Retirada sintética concurrente",
                            )
                    elif mode == "inactive-reviewer":
                        Account.objects.select_for_update().get(pk=source[1].pk)
                        Account.objects.filter(pk=source[1].pk).update(is_active=False)
                    elif mode == "changed-target":
                        Account.objects.select_for_update().get(pk=source[0].pk)
                        Account.objects.filter(pk=source[0].pk).update(
                            email="changed@example.invalid"
                        )
                    elif mode == "changed-contact":
                        RecoveryRequest.objects.select_for_update().get(pk=source[4].pk)
                        RecoveryRequest.objects.filter(pk=source[4].pk).update(
                            reply_contact="unreviewed@example.invalid"
                        )
                    held.set()
                    assert release.wait(10)
                    if mode == "first-rollback":
                        raise RuntimeError("Rollback sintético.")
                return pid
            except RuntimeError:
                return pid
        finally:
            connections.close_all()

    def second():
        try:
            assert held.wait(8)
            pids.put(session())
            try:
                decide(
                    source,
                    decision="rejected" if mode == "approve-reject" else "approved",
                    operation=OperationContext.start(clock=clock),
                )
                return True
            except RecoveryFailure:
                return False
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(first), pool.submit(second)
        pid = pids.get(timeout=10)
        try:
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
            if mode == "expired-wait":
                clock.instant = NOW + timedelta(seconds=1)
        finally:
            release.set()
        assert a.result(timeout=15) != pid
        assert b.result(timeout=15) == (mode == "first-rollback")
    assert OutboxMessage.objects.count() == (
        1 if mode in ("double-approve", "approve-reject", "first-rollback") else 0
    )
