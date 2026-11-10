"""Alta y rollback reales; corpus sintético y PostgreSQL efímero identificado."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from queue import Queue
from threading import Event
from time import monotonic

import pytest
from django.db import IntegrityError, connection, connections, transaction
from django.test.utils import CaptureQueriesContext

from application.delivery.sources import DeliveryTemplate
from application.delivery.worker import OutboxWorker
from application.identity import registration as service
from core.clock import FixedClock
from core.correlation import OperationContext
from modules.academics.models import Institution, InstitutionalDomain, PersonalVerification
from modules.access.models import Grant
from modules.audit import commands as audit_commands
from modules.audit.models import AuditEvent
from modules.identity.commands import registration as identity_commands
from modules.identity.contracts.registration import EmailConfirmationPolicy, RegistrationInputError
from modules.identity.models import Account, EmailChallenge
from modules.notifications.commands import identity as notification_commands
from modules.notifications.contracts.delivery import DeliveryResult, RenderedEmail, TransportResult
from modules.notifications.contracts.identity import EMAIL_CONFIRMATION_TEMPLATE
from modules.notifications.models import OutboxMessage
from modules.profiles.models import Profile

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]
NOW = datetime(2026, 11, 9, 12, tzinfo=UTC)
PASSWORD = "  Sintética#72-Ciencia#Mar  "
ADDRESS = "Persona@Example.invalid"


def context(clock=None):
    return OperationContext.start(clock=clock or FixedClock(NOW))


def register(**changes):
    args = dict(email=ADDRESS, password=PASSWORD, operation=context())
    return service.register_account(**{**args, **changes})


def counts():
    return tuple(
        model.objects.count() for model in (Account, EmailChallenge, AuditEvent, OutboxMessage)
    )


def test_registration_persists_correlated_account_challenge_and_private_intent(monkeypatch):
    def no_transport(*args, **kwargs):
        raise AssertionError("El alta no debe enviar correo.")

    monkeypatch.setattr("django.core.mail.send_mail", no_transport)
    operation = context()
    receipt = register(email="  " + ADDRESS + "  ", operation=operation)
    account, challenge = Account.objects.get(), EmailChallenge.objects.get()
    event, outbox = AuditEvent.objects.get(), OutboxMessage.objects.get()
    assert counts() == (1, 1, 1, 1)
    assert account.email == ADDRESS and account.check_password(PASSWORD)
    assert not account.check_password(PASSWORD.strip())
    assert not account.is_staff and not account.is_superuser and account.is_active
    assert account.last_login is None
    assert not account.groups.exists() and not account.user_permissions.exists()
    assert challenge.account_id == account.pk and challenge.email_snapshot == ADDRESS
    assert challenge.purpose == "email_confirmation" and challenge.key_version == "v1"
    assert challenge.created_at == NOW and challenge.expires_at == NOW + timedelta(days=1)
    assert challenge.consumed_at is None and challenge.invalidated_at is None
    assert outbox.challenge_id == challenge.pk and outbox.recipient_account_id == account.pk
    assert outbox.status == "pending" and outbox.channel == "email"
    assert outbox.destination == ADDRESS and outbox.template_key == EMAIL_CONFIRMATION_TEMPLATE
    assert outbox.payload == {"challenge_id": str(challenge.pk)}
    assert outbox.idempotency_key == f"identity.email_confirmation:{challenge.pk}"
    assert outbox.available_at == NOW and outbox.notice_id is None
    assert event.actor_kind == "system" and event.context_kind == "system"
    assert event.actor_account_id is None and event.correlation_id == operation.correlation_id
    assert event.action_code == "identity.account.register" and event.resource_id == account.pk
    assert event.after_state == {"status": "active", "related_resource_id": str(challenge.pk)}
    for model in (Profile, PersonalVerification, Grant):
        assert not model.objects.exists()
    assert asdict(receipt) == {"message": service.REGISTRATION_MESSAGE}
    assert ADDRESS not in repr(receipt) and PASSWORD not in repr(receipt)
    assert PASSWORD not in str(outbox.payload) and ADDRESS not in str(event.after_state)


@pytest.mark.parametrize("existing_state", ["ordinary", "inactive", "technical_superuser"])
def test_duplicate_is_uniform_and_leaves_every_existing_record_unchanged(existing_state):
    first = register()
    account = Account.objects.get()
    if existing_state == "inactive":
        Account.objects.filter(pk=account.pk).update(is_active=False)
    if existing_state == "technical_superuser":
        Account.objects.filter(pk=account.pk).update(is_staff=True, is_superuser=True)
    before = tuple(
        tuple(model.objects.values())
        for model in (Account, EmailChallenge, AuditEvent, OutboxMessage)
    )
    repeated = register(email=ADDRESS.upper(), password="Otra#93-PorElMar#Nueva")
    after = tuple(
        tuple(model.objects.values())
        for model in (Account, EmailChallenge, AuditEvent, OutboxMessage)
    )
    assert repeated == first and after == before
    account.refresh_from_db()
    assert account.check_password(PASSWORD)


def test_both_paths_hash_once_without_reading_existing_email_first(monkeypatch):
    calls = []
    original = Account.set_password

    def derive(account, raw_password):
        calls.append(raw_password)
        return original(account, raw_password)

    monkeypatch.setattr(Account, "set_password", derive)
    with CaptureQueriesContext(connection) as queries:
        register()
        register(email=ADDRESS.lower())
    assert calls == [PASSWORD, PASSWORD]
    assert not any('LOWER("identity_account"."email")' in item["sql"] for item in queries)


def test_typing_even_a_recognized_domain_does_not_verify_or_create_profile():
    reviewer = Account.objects.create_user("reviewer@example.invalid")
    institution = Institution.objects.create(
        name="Universidad sintética", kind="university", origin="curated"
    )
    domain = InstitutionalDomain.objects.create(
        domain_ascii="university.example.invalid",
        institution=institution,
        status="recognized",
        evidence_reference="synthetic-only",
        decided_by=reviewer,
        decided_at=NOW,
    )
    with CaptureQueriesContext(connection) as queries:
        register(email="student@" + domain.domain_ascii)
    assert not PersonalVerification.objects.exists() and not Profile.objects.exists()
    assert not Grant.objects.exists()
    assert not any('"academics_' in item["sql"] for item in queries)


@pytest.mark.parametrize("stage", ["account", "challenge", "audit", "outbox"])
def test_failure_after_each_owner_write_rolls_back_the_entire_registration(monkeypatch, stage):
    owner, name = {
        "account": (identity_commands, "create_registration_account"),
        "challenge": (identity_commands, "create_initial_confirmation"),
        "audit": (audit_commands, "append_event"),
        "outbox": (notification_commands, "enqueue_initial_confirmation"),
    }[stage]
    original = getattr(owner, name)

    def fail(**kwargs):
        original(**kwargs)
        raise RuntimeError("fallo sintético después de escribir")

    monkeypatch.setattr(owner, name, fail)
    with pytest.raises(RuntimeError, match="fallo sintético"):
        register()
    assert counts() == (0, 0, 0, 0)


def test_an_outer_rollback_reverts_even_an_already_returned_receipt():
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            assert register().message == service.REGISTRATION_MESSAGE
            raise RuntimeError("fallo exterior sintético")
    assert counts() == (0, 0, 0, 0)


def test_other_unique_violations_are_not_disguised_as_an_existing_email(monkeypatch):
    existing = Account.objects.create_user("unrelated@example.invalid")
    original = Account.objects.create_user
    monkeypatch.setattr(
        Account.objects, "create_user", lambda **kwargs: original(**kwargs, id=existing.pk)
    )
    with pytest.raises(IntegrityError) as error:
        register()
    assert error.value.__cause__.diag.constraint_name == "identity_account_pkey"
    assert counts() == (1, 0, 0, 0)
    assert Account.objects.get().email == "unrelated@example.invalid"


def test_outbox_unique_failure_reverts_account_challenge_audit_and_first_intent(monkeypatch):
    original = notification_commands.enqueue_initial_confirmation

    def duplicate(**kwargs):
        original(**kwargs)
        return original(**kwargs)

    monkeypatch.setattr(notification_commands, "enqueue_initial_confirmation", duplicate)
    with pytest.raises(IntegrityError) as error:
        register()
    assert error.value.__cause__.diag.constraint_name == "uq_t35_key01"
    assert counts() == (0, 0, 0, 0)


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("password", ["corta", "123456789", " " * 8])
def test_password_policy_is_applied_independently_of_account_existence(existing, password):
    if existing:
        register()
    before = counts()
    with pytest.raises(RegistrationInputError) as error:
        register(password=password)
    assert all(issue.field == "password" for issue in error.value.issues)
    assert counts() == before and password not in str(error.value)


def test_policy_uses_server_ttl_and_key_version_and_does_not_sign():
    register(policy=EmailConfirmationPolicy(ttl_seconds=600, key_version="rotation-2"))
    challenge = EmailChallenge.objects.get()
    assert challenge.expires_at == NOW + timedelta(minutes=10)
    assert challenge.key_version == "rotation-2"
    assert set(OutboxMessage.objects.get().payload) == {"challenge_id"}


def worker_session():
    with connection.cursor() as cursor:
        cursor.execute("SET lock_timeout='12s'")
        cursor.execute("SET statement_timeout='20s'")
        cursor.execute("SELECT pg_backend_pid()")
        return cursor.fetchone()[0]


@pytest.mark.parametrize("commit_first", [True, False])
def test_concurrent_same_email_waits_on_unique_constraint_and_preserves_one_graph(commit_first):
    held, release = Event(), Event()
    waiter_pid = Queue()

    class AdjustableClock:
        instant = NOW

        def now(self):
            return self.instant

    clock = AdjustableClock()

    def first():
        try:
            try:
                with transaction.atomic():
                    pid = worker_session()
                    receipt = register()
                    held.set()
                    assert release.wait(10)
                    if not commit_first:
                        raise RuntimeError("rollback sintético")
                return pid, receipt
            except RuntimeError:
                return pid, None
        finally:
            connections.close_all()

    def second():
        try:
            assert held.wait(8)
            waiter_pid.put(worker_session())
            return register(email=ADDRESS.upper(), operation=context(clock))
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        owner = pool.submit(first)
        waiter = pool.submit(second)
        pid = waiter_pid.get(timeout=10)
        try:
            deadline, blocking = monotonic() + 8, []
            while monotonic() < deadline:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_blocking_pids(%s)", [pid])
                    blocking = cursor.fetchone()[0]
                if blocking:
                    break
                Event().wait(0.01)
            assert blocking, "Debe observarse una espera real sobre la primera transacción."
            clock.instant = NOW + timedelta(hours=2)
        finally:
            release.set()
        owner_pid, first_receipt = owner.result(timeout=15)
        second_receipt = waiter.result(timeout=15)
    assert owner_pid != pid and counts() == (1, 1, 1, 1)
    assert second_receipt.message == service.REGISTRATION_MESSAGE
    if commit_first:
        assert second_receipt == first_receipt
        assert EmailChallenge.objects.get().created_at == NOW
    else:
        assert first_receipt is None
        challenge = EmailChallenge.objects.get()
        assert challenge.created_at == clock.instant
        assert challenge.expires_at == clock.instant + timedelta(days=1)


def test_outbox_is_invisible_to_a_worker_until_the_outer_transaction_commits():
    class MemoryTransport:
        supports_idempotency = False
        timeout_seconds = 1

        def __init__(self):
            self.sent = []

        def send(self, message):
            assert not connection.in_atomic_block
            self.sent.append(message)
            return TransportResult(DeliveryResult.ACCEPTED)

    transport = MemoryTransport()
    template = DeliveryTemplate(
        EMAIL_CONFIRMATION_TEMPLATE,
        "challenge",
        lambda ctx: RenderedEmail("Prueba sintética", "Sin enlaces o firmas utilizables"),
        purpose="email_confirmation",
        key_versions=frozenset({"v1"}),
    )

    def consume():
        try:
            return OutboxWorker(transport=transport, templates=(template,)).run_once(
                operation=context()
            )
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            register()
            assert pool.submit(consume).result(timeout=8).status == "empty"
            assert not transport.sent
        assert pool.submit(consume).result(timeout=8).status == "accepted"
    assert len(transport.sent) == 1 and OutboxMessage.objects.get().status == "sent"
