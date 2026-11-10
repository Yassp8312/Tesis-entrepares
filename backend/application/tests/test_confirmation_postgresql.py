"""Control, respaldo, rollback y concurrencia reales en la base efímera identificada."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from io import StringIO
from queue import Queue
from threading import Event
from time import monotonic
from urllib.parse import parse_qs, urlsplit

import pytest
from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, connections, transaction

from application.delivery.confirmation import email_confirmation_template
from application.delivery.transports import DjangoEmailTransport
from application.delivery.worker import OutboxWorker
from application.identity import confirmation as service
from core.clock import FixedClock
from core.correlation import OperationContext
from modules.academics.models import Institution, InstitutionalDomain, PersonalVerification
from modules.access.models import Grant
from modules.audit.models import AuditEvent
from modules.identity.contracts.confirmation import InvalidConfirmation
from modules.identity.models import Account, EmailChallenge
from modules.identity.selectors.confirmation import lock_confirmation_data
from modules.notifications.commands.identity import enqueue_initial_confirmation
from modules.notifications.contracts.identity import EmailConfirmationIntent
from modules.notifications.models import DeliveryAttempt, OutboxMessage
from modules.profiles.models import Profile

from .test_confirmation import SECRET, signer

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]
NOW = datetime(2026, 11, 10, 12, tzinfo=UTC)


def context(now=NOW):
    return OperationContext.start(clock=FixedClock(now))


@pytest.fixture
def source():
    return make_source()


def make_source():
    account = Account.objects.create_user("Persona@Example.invalid")
    challenge = EmailChallenge.objects.create(
        account=account,
        purpose="email_confirmation",
        email_snapshot=account.email,
        key_version="v1",
        created_at=NOW - timedelta(minutes=5),
        expires_at=NOW + timedelta(days=1),
    )
    with transaction.atomic():
        data = lock_confirmation_data(challenge_id=challenge.pk, account_id=account.pk)
    return account, challenge, signer().issue(data)


def consume(source, **kwargs):
    return service.consume_email_confirmation(
        **{
            "token": source[2],
            "signer": signer(),
            "operation": context(),
            **kwargs,
        }
    )


def domain(source, *, name="example.invalid", status="recognized", decided_at=None):
    reviewer = Account.objects.create_user("reviewer@example.invalid")
    institution = Institution.objects.create(
        name="Institución sintética", kind="university", origin="curated"
    )
    return InstitutionalDomain.objects.create(
        institution=institution,
        domain_ascii=name,
        status=status,
        evidence_reference="synthetic-private-reference",
        decided_by=reviewer,
        decided_at=decided_at or NOW - timedelta(days=1),
    )


def snapshot():
    return tuple(
        tuple(model.objects.order_by("pk").values())
        for model in (Account, EmailChallenge, PersonalVerification, AuditEvent, OutboxMessage)
    )


def test_consume_confirms_only_control_no_session_profile_merits_or_grants(source):
    result = consume(source)
    assert asdict(result) == {
        "email_confirmed": True,
        "personal_verified": False,
        "automatic_verification_applied": False,
    }
    source[1].refresh_from_db()
    assert source[1].consumed_at == NOW
    assert not any(model.objects.exists() for model in (Profile, Grant, PersonalVerification))
    assert source[0].last_login is None
    event = AuditEvent.objects.get()
    assert event.actor_kind == "system" and event.actor_account_id is None
    assert source[2] not in str(event.after_state) and source[0].email not in str(event.after_state)
    before = snapshot()
    with pytest.raises(InvalidConfirmation):
        consume(source)
    assert snapshot() == before


@pytest.mark.parametrize(
    "recognized,procedure,expected",
    [(True, None, False), (True, "synthetic-PB03-v1", True), (False, "synthetic-PB03-v1", False)],
)
def test_backing_requires_exact_recognition_and_explicit_procedure(
    source, recognized, procedure, expected
):
    recognized_domain = domain(source, status="recognized" if recognized else "pending")
    result = consume(source, domain_procedure_reference=procedure)
    assert result.email_confirmed and result.personal_verified == expected
    assert result.automatic_verification_applied == expected
    assert PersonalVerification.objects.count() == int(expected)
    if expected:
        backing = PersonalVerification.objects.get()
        assert backing.account_id == source[0].pk and backing.challenge_id == source[1].pk
        assert backing.domain_id == recognized_domain.pk and backing.decided_at == NOW
        assert backing.decided_by_id is None and backing.evidence_reference == procedure
        assert backing.academic_scope_id is None and backing.status == "approved"
        assert AuditEvent.objects.count() == 2
    assert not Profile.objects.exists() and not Grant.objects.exists()


@pytest.mark.parametrize(
    "name,status,decided",
    [
        ("invalid", "recognized", None),
        ("sub.example.invalid", "recognized", None),
        ("example.invalid", "withdrawn", None),
        ("example.invalid", "recognized", NOW + timedelta(seconds=1)),
    ],
)
def test_unmatched_withdrawn_or_future_recognition_cannot_grant_backing(
    source, name, status, decided
):
    domain(source, name=name, status=status, decided_at=decided)
    assert not consume(source, domain_procedure_reference="synthetic-PB03").personal_verified
    assert not PersonalVerification.objects.exists()


@pytest.mark.parametrize(
    "change",
    [
        "inactive",
        "address",
        "snapshot",
        "purpose",
        "version",
        "consumed",
        "invalidated",
        "expired",
        "future",
        "signed-address",
        "signed-expiry",
        "signed-owner",
        "signed-challenge",
    ],
)
def test_invalid_current_state_or_foreign_binding_has_no_effect(source, change):
    account, challenge, token = source
    if change == "inactive":
        Account.objects.filter(pk=account.pk).update(is_active=False)
    elif change == "address":
        Account.objects.filter(pk=account.pk).update(email="new@example.invalid")
    elif change in (
        "snapshot",
        "purpose",
        "version",
        "consumed",
        "invalidated",
        "expired",
        "future",
    ):
        field, value = {
            "snapshot": ("email_snapshot", "new@example.invalid"),
            "purpose": ("purpose", "password_reset"),
            "version": ("key_version", "v2"),
            "consumed": ("consumed_at", NOW),
            "invalidated": ("invalidated_at", NOW),
            "expired": ("expires_at", NOW),
            "future": ("created_at", NOW + timedelta(seconds=1)),
        }[change]
        EmailChallenge.objects.filter(pk=challenge.pk).update(**{field: value})
    else:
        from uuid import uuid4

        with transaction.atomic():
            data = lock_confirmation_data(challenge_id=challenge.pk, account_id=account.pk)
        change_args = {
            "signed-address": {"email_snapshot": "other@example.invalid"},
            "signed-expiry": {"expires_at": NOW + timedelta(hours=2)},
            "signed-owner": {"account_id": Account.objects.create_user("other@example.invalid").pk},
            "signed-challenge": {"challenge_id": uuid4()},
        }
        token = signer().issue(replace(data, **change_args[change]))
    before = snapshot()
    with pytest.raises(InvalidConfirmation):
        consume(source, token=token)
    assert snapshot() == before


def test_expiry_is_exclusive_and_checked_with_injected_clock_after_locks(source):
    with pytest.raises(InvalidConfirmation):
        consume(source, operation=context(source[1].expires_at))
    assert consume(
        source, operation=context(source[1].expires_at - timedelta(microseconds=1))
    ).email_confirmed


def test_existing_backing_remains_distinct_from_automatic_application_in_this_consumption(source):
    recognized = domain(source)
    old = EmailChallenge.objects.create(
        account=source[0],
        purpose="email_confirmation",
        email_snapshot=source[0].email,
        key_version="v1",
        created_at=NOW - timedelta(days=3),
        expires_at=NOW - timedelta(days=1),
        consumed_at=NOW - timedelta(days=2),
    )
    backing = PersonalVerification.objects.create(
        account=source[0],
        method="institutional_email",
        status="approved",
        challenge=old,
        domain=recognized,
        decided_at=old.consumed_at,
        decision_reason="synthetic_previous_backing",
    )
    result = consume(source)
    assert result.personal_verified and not result.automatic_verification_applied
    assert list(PersonalVerification.objects.values_list("pk", flat=True)) == [backing.pk]


def test_request_does_not_invalidate_password_reset_or_extend_recent_registration_intent(source):
    queue(source)
    EmailChallenge.objects.filter(pk=source[1].pk).update(created_at=NOW - timedelta(seconds=30))
    reset = EmailChallenge.objects.create(
        account=source[0],
        purpose="password_reset",
        email_snapshot=source[0].email,
        key_version="v1",
        created_at=NOW - timedelta(minutes=5),
        expires_at=NOW + timedelta(hours=1),
    )
    before = snapshot()
    service.request_email_confirmation(
        account_id=source[0].pk, signer=signer(), operation=context()
    )
    assert snapshot() == before
    service.request_email_confirmation(
        account_id=source[0].pk, signer=signer(), operation=context(NOW + timedelta(minutes=1))
    )
    reset.refresh_from_db()
    assert reset.invalidated_at is None and reset.consumed_at is None


@pytest.mark.parametrize("stage", ["consume", "backing", "audit"])
def test_failure_after_each_write_rolls_back_consumption_backing_and_audit(
    source, stage, monkeypatch
):
    domain(source)
    module, name = {
        "consume": (service.identity_commands, "consume_confirmation"),
        "backing": (service, "apply_automatic_backing"),
        "audit": (service.audit_commands, "append_event"),
    }[stage]
    original = getattr(module, name)

    def fail(**kwargs):
        original(**kwargs)
        raise RuntimeError("fallo sintético privado")

    monkeypatch.setattr(module, name, fail)
    before = snapshot()
    with pytest.raises(RuntimeError):
        consume(source, domain_procedure_reference="synthetic-PB03")
    assert snapshot() == before


def test_outer_transaction_can_revert_a_returned_confirmation(source):
    before = snapshot()
    with pytest.raises(RuntimeError), transaction.atomic():
        assert consume(source).email_confirmed
        raise RuntimeError("rollback sintético")
    assert snapshot() == before


def test_request_has_short_reuse_window_then_invalidates_old_links_without_extending(source):
    account, initial, old_token = source
    args = dict(account_id=account.pk, signer=signer(), operation=context())
    assert service.request_email_confirmation(**args) == service.CONFIRMATION_REQUEST_MESSAGE
    first = EmailChallenge.objects.exclude(pk=initial.pk).get()
    expiry = first.expires_at
    assert OutboxMessage.objects.count() == 1 and AuditEvent.objects.count() == 1
    service.request_email_confirmation(
        **{**args, "operation": context(NOW + timedelta(seconds=59))}
    )
    assert EmailChallenge.objects.count() == 2 and OutboxMessage.objects.count() == 1
    first.refresh_from_db()
    assert first.expires_at == expiry
    service.request_email_confirmation(
        **{**args, "operation": context(NOW + timedelta(seconds=60))}
    )
    first.refresh_from_db()
    assert first.invalidated_at == NOW + timedelta(seconds=60)
    assert EmailChallenge.objects.count() == 3 and OutboxMessage.objects.count() == 2
    with pytest.raises(InvalidConfirmation):
        consume(source, token=old_token)


def test_confirmed_address_request_is_uniform_without_new_intent(source):
    consume(source)
    before = snapshot()
    assert (
        service.request_email_confirmation(
            account_id=source[0].pk, signer=signer(), operation=context()
        )
        == service.CONFIRMATION_REQUEST_MESSAGE
    )
    assert snapshot() == before


@pytest.mark.parametrize("stage", ["outbox", "audit"])
def test_request_failure_restores_invalidated_challenge_and_all_new_records(
    source, stage, monkeypatch
):
    target, name = (
        (service, "enqueue_initial_confirmation")
        if stage == "outbox"
        else (service.audit_commands, "append_event")
    )
    original = getattr(target, name)

    def fail(**kwargs):
        original(**kwargs)
        raise RuntimeError("fallo sintético")

    monkeypatch.setattr(target, name, fail)
    before = snapshot()
    with pytest.raises(RuntimeError):
        service.request_email_confirmation(
            account_id=source[0].pk, signer=signer(), operation=context()
        )
    assert snapshot() == before


def queue(source):
    with transaction.atomic():
        enqueue_initial_confirmation(
            intent=EmailConfirmationIntent(source[1].pk, source[0].pk, source[0].email),
            operation=context(),
        )


def test_real_template_sends_outside_atomic_and_consumable_link_never_enters_outbox_payload(source):
    queue(source)
    worker = OutboxWorker(
        transport=DjangoEmailTransport(),
        templates=(
            email_confirmation_template(
                signer=signer(), origin="https://entrepares.example.invalid"
            ),
        ),
    )
    assert worker.run_once(operation=context()).status == "accepted"
    message = mail.outbox[-1]
    link = next(line for line in message.body.splitlines() if line.startswith("https://"))
    parsed = urlsplit(link)
    assert parsed.path == "/confirmar-correo" and not parsed.query
    token = parse_qs(parsed.fragment)["token"][0]
    assert consume(source, token=token).email_confirmed
    outbox = OutboxMessage.objects.get()
    assert outbox.payload == {"challenge_id": str(source[1].pk)} and outbox.status == "sent"
    assert token not in str(outbox.payload) and token not in str(list(AuditEvent.objects.values()))
    assert SECRET not in message.body
    assert DeliveryAttempt.objects.get().result == "accepted"


def test_cli_missing_origin_leaves_queue_unclaimed_then_configured_cli_emits_only_counts(
    source, settings, monkeypatch
):
    queue(source)
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = ""
    output = StringIO()
    with pytest.raises(CommandError):
        call_command("deliver_outbox", limit=1, stdout=output)
    assert OutboxMessage.objects.get().status == "pending" and not DeliveryAttempt.objects.exists()
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = "https://entrepares.example.invalid"
    settings.EMAIL_CONFIRMATION_SIGNING_KEYS = {"v1": SECRET}
    monkeypatch.setattr(
        "modules.notifications.management.commands.deliver_outbox.SystemClock",
        lambda: FixedClock(NOW),
    )
    call_command("deliver_outbox", limit=1, stdout=output)
    assert '"accepted": 1' in output.getvalue()
    assert source[0].email not in output.getvalue() and "token" not in output.getvalue()


@pytest.mark.parametrize(
    "mode", ["double-consume", "first-rollback", "expiry-wait", "address-change", "withdrawal"]
)
def test_concurrent_transitions_wait_and_reread_authority_time_and_consumption(source, mode):
    account, challenge, _ = source
    domain_record = domain(source) if mode == "withdrawal" else None
    held, release = Event(), Event()
    pids = Queue()

    class Clock:
        instant = NOW

        def now(self):
            return self.instant

    clock = Clock()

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
                    if mode in ("double-consume", "first-rollback"):
                        consume(source)
                    elif mode == "withdrawal":
                        InstitutionalDomain.objects.select_for_update().get(pk=domain_record.pk)
                        InstitutionalDomain.objects.filter(pk=domain_record.pk).update(
                            status="withdrawn"
                        )
                    else:
                        Account.objects.select_for_update().get(pk=account.pk)
                        if mode == "address-change":
                            Account.objects.filter(pk=account.pk).update(
                                email="changed@example.invalid"
                            )
                    held.set()
                    assert release.wait(10)
                    if mode == "first-rollback":
                        raise RuntimeError("rollback sintético")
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
                return consume(
                    source,
                    operation=OperationContext.start(clock=clock),
                    domain_procedure_reference="synthetic-PB03" if domain_record else None,
                )
            except InvalidConfirmation:
                return None
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first_future, second_future = pool.submit(first), pool.submit(second)
        pid = pids.get(timeout=10)
        try:
            deadline, blockers = monotonic() + 8, []
            while monotonic() < deadline:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_blocking_pids(%s)", [pid])
                    blockers = cursor.fetchone()[0]
                if blockers:
                    break
                Event().wait(0.01)
            assert blockers
            if mode == "expiry-wait":
                clock.instant = challenge.expires_at
        finally:
            release.set()
        assert first_future.result(timeout=15) != pid
        result = second_future.result(timeout=15)
    assert (result is not None) == (mode in ("first-rollback", "withdrawal"))
    if result:
        assert result.email_confirmed and not result.automatic_verification_applied
    assert not PersonalVerification.objects.exists()
