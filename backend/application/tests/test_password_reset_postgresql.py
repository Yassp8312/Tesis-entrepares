"""Restablecimiento real, rollback y carreras en el PostgreSQL efímero identificado."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from queue import Queue
from threading import Event
from time import monotonic
from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.auth.hashers import make_password
from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, connections, transaction

from application.identity import password_reset as service
from core.clock import FixedClock
from core.correlation import OperationContext
from modules.academics.models import AcademicScope, Institution, PersonalVerification
from modules.audit.models import AuditEvent
from modules.identity.contracts.password_reset import InvalidPasswordReset
from modules.identity.contracts.registration import RegistrationInputError
from modules.identity.models import Account, EmailChallenge
from modules.identity.selectors.confirmation import lock_confirmation_data
from modules.identity.selectors.password_reset import lock_reset_credentials
from modules.notifications.models import DeliveryAttempt, OutboxMessage

from .test_password_reset import NEW_PASSWORD, NOW, PASSWORD, SECRET, signer

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]


def context(now=NOW):
    return OperationContext.start(clock=FixedClock(now))


def make_source(*, requested=True):
    account = Account.objects.create_user("Persona@Example.invalid", PASSWORD)
    EmailChallenge.objects.create(
        account=account,
        purpose="email_confirmation",
        email_snapshot=account.email,
        key_version="v1",
        created_at=NOW - timedelta(minutes=10),
        consumed_at=NOW - timedelta(minutes=5),
        expires_at=NOW + timedelta(days=1),
    )
    if not requested:
        return account, None, None
    request(account)
    challenge = EmailChallenge.objects.get(purpose="password_reset")
    return account, challenge, token_for(challenge)


def token_for(challenge):
    with transaction.atomic():
        credentials = lock_reset_credentials(account_id=challenge.account_id)
        data = lock_confirmation_data(challenge_id=challenge.pk, account_id=challenge.account_id)
        return signer().issue(data, credentials)


def request(account, now=NOW):
    return service.request_password_reset(
        email=account.email, signer=signer(), operation=context(now)
    )


def consume(source, **kwargs):
    service.consume_password_reset(
        **{
            "token": source[2],
            "new_password": NEW_PASSWORD,
            "signer": signer(),
            "operation": context(),
            **kwargs,
        }
    )


def snapshot():
    return tuple(
        tuple(m.objects.order_by("pk").values())
        for m in (Account, EmailChallenge, PersonalVerification, AuditEvent, OutboxMessage)
    )


@pytest.fixture
def source():
    return make_source()


def test_request_uses_exact_controlled_destination_and_uniform_receipt():
    account, _, _ = make_source(requested=False)
    result = service.request_password_reset(
        email="  " + account.email.swapcase() + "  ", signer=signer(), operation=context()
    )
    assert result == service.PASSWORD_RESET_MESSAGE
    out = OutboxMessage.objects.get()
    challenge = EmailChallenge.objects.get(purpose="password_reset")
    assert out.destination == account.email and out.recipient_account_id == account.pk
    assert out.payload == {"challenge_id": str(challenge.pk)}
    assert out.template_key == "identity.password_reset.v1"
    assert challenge.expires_at == NOW + timedelta(minutes=30)
    assert AuditEvent.objects.get().actor_account_id is None
    assert not PersonalVerification.objects.exists()


@pytest.mark.parametrize("mode", ["unknown", "inactive", "unusable"])
def test_ineligible_requests_have_same_receipt_and_no_effects(mode):
    account, _, _ = make_source(requested=False)
    if mode == "inactive":
        Account.objects.filter(pk=account.pk).update(is_active=False)
    if mode == "unusable":
        account.set_unusable_password()
        account.save(update_fields=["password"])
    before = snapshot()
    result = service.request_password_reset(
        email="missing@example.invalid" if mode == "unknown" else account.email,
        signer=signer(),
        operation=context(),
    )
    assert result == service.PASSWORD_RESET_MESSAGE and snapshot() == before


def test_control_of_registered_address_recovers_an_unconfirmed_account_without_backing():
    account, _, _ = make_source(requested=False)
    EmailChallenge.objects.all().delete()
    request(account)
    challenge = EmailChallenge.objects.get(purpose="password_reset")
    token = token_for(challenge)
    consume((account, challenge, token))
    account.refresh_from_db()
    assert account.check_password(NEW_PASSWORD)
    assert not EmailChallenge.objects.filter(purpose="email_confirmation").exists()
    assert not PersonalVerification.objects.exists()


def test_repetition_does_not_renew_or_resend_and_later_request_invalidates_only_reset(source):
    before = snapshot()
    request(source[0], NOW + timedelta(seconds=59))
    assert snapshot() == before
    request(source[0], NOW + timedelta(seconds=60))
    source[1].refresh_from_db()
    assert source[1].invalidated_at == NOW + timedelta(seconds=60)
    assert OutboxMessage.objects.count() == 2
    assert EmailChallenge.objects.get(purpose="email_confirmation").invalidated_at is None
    with pytest.raises(InvalidPasswordReset):
        consume(source)


def test_consume_changes_only_password_consumes_once_and_invalidates_other_pending(source):
    other = EmailChallenge.objects.create(
        account=source[0],
        purpose="password_reset",
        email_snapshot=source[0].email,
        key_version="v1",
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=20),
    )
    other_token = token_for(other)
    previous = (source[0].email, source[0].is_staff, source[0].is_superuser, source[0].last_login)
    assert consume(source) is None
    source[0].refresh_from_db()
    source[1].refresh_from_db()
    other.refresh_from_db()
    assert source[0].check_password(NEW_PASSWORD) and not source[0].check_password(PASSWORD)
    assert (
        source[0].email,
        source[0].is_staff,
        source[0].is_superuser,
        source[0].last_login,
    ) == previous
    assert source[1].consumed_at == NOW and source[1].invalidated_at is None
    assert other.invalidated_at == NOW and other.consumed_at is None
    confirmation = EmailChallenge.objects.get(purpose="email_confirmation")
    assert confirmation.consumed_at is not None and confirmation.invalidated_at is None
    before = snapshot()
    for token in (source[2], other_token):
        with pytest.raises(InvalidPasswordReset):
            consume(source, token=token)
    assert snapshot() == before


@pytest.mark.parametrize(
    "mode",
    [
        "expired",
        "future-created",
        "consumed",
        "invalidated",
        "inactive",
        "email-change",
        "snapshot-change",
        "version-change",
        "other-purpose",
        "password-change",
        "last-login-change",
    ],
)
def test_invalid_current_state_never_changes_password_or_audit(source, mode):
    account, challenge, _ = source
    if mode == "expired":
        op = context(challenge.expires_at)
    else:
        op = context()
    if mode == "future-created":
        EmailChallenge.objects.filter(pk=challenge.pk).update(created_at=NOW + timedelta(seconds=1))
    if mode == "consumed":
        EmailChallenge.objects.filter(pk=challenge.pk).update(consumed_at=NOW)
    if mode == "invalidated":
        EmailChallenge.objects.filter(pk=challenge.pk).update(invalidated_at=NOW)
    if mode == "inactive":
        Account.objects.filter(pk=account.pk).update(is_active=False)
    if mode == "email-change":
        Account.objects.filter(pk=account.pk).update(email="changed@example.invalid")
    if mode == "snapshot-change":
        EmailChallenge.objects.filter(pk=challenge.pk).update(
            email_snapshot="wrong@example.invalid"
        )
    if mode == "version-change":
        EmailChallenge.objects.filter(pk=challenge.pk).update(key_version="v2")
    if mode == "other-purpose":
        EmailChallenge.objects.filter(pk=challenge.pk).update(purpose="email_confirmation")
    if mode == "password-change":
        Account.objects.filter(pk=account.pk).update(password=make_password("Another#74-Pass-Test"))
    if mode == "last-login-change":
        Account.objects.filter(pk=account.pk).update(last_login=NOW)
    before = snapshot()
    with pytest.raises(InvalidPasswordReset):
        consume(source, operation=op)
    assert snapshot() == before


@pytest.mark.parametrize(
    "password", ["short", "1234567890123456", "password123", "Persona@Example.invalid"]
)
def test_password_policy_failure_keeps_link_available(source, password):
    before = snapshot()
    with pytest.raises(RegistrationInputError):
        consume(source, new_password=password)
    assert snapshot() == before


@pytest.mark.parametrize(
    "phase",
    ["request-outbox", "request-audit", "consume-command", "consume-audit", "password-save"],
)
def test_failure_after_writes_rolls_back_every_owner(source, monkeypatch, phase):
    def failing(original):
        def wrapped(*args, **kwargs):
            original(*args, **kwargs)
            raise RuntimeError("synthetic-fault")

        return wrapped

    if phase.endswith("audit"):
        monkeypatch.setattr(
            service.audit_commands, "append_event", failing(service.audit_commands.append_event)
        )
    elif phase == "request-outbox":
        monkeypatch.setattr(
            service, "enqueue_password_reset", failing(service.enqueue_password_reset)
        )
    elif phase == "consume-command":
        monkeypatch.setattr(
            service.identity_commands,
            "consume_password_reset",
            failing(service.identity_commands.consume_password_reset),
        )
    else:
        monkeypatch.setattr(Account, "save", failing(Account.save))
    before = snapshot()
    with pytest.raises(RuntimeError):
        request(source[0], NOW + timedelta(minutes=2)) if phase.startswith("request") else consume(
            source
        )
    assert snapshot() == before


@pytest.mark.parametrize("mode", ["request", "consume"])
def test_outer_rollback_reverts_a_returned_result(source, mode):
    before = snapshot()
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            request(source[0], NOW + timedelta(minutes=2)) if mode == "request" else consume(source)
            raise RuntimeError("outer-rollback")
    assert snapshot() == before


def test_reset_preserves_preexisting_personal_backing_and_affiliation(source):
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
        decided_by=source[0],
        decided_at=NOW,
        decision_reason="Respaldo sintético previo al restablecimiento",
    )
    before = list(PersonalVerification.objects.values())
    consume(source)
    assert list(PersonalVerification.objects.values()) == before
    assert AcademicScope.objects.get().institution_id == institution.pk


def test_expiry_during_hash_derivation_does_not_save_or_consume(source, monkeypatch):
    class Clock:
        instant = NOW

        def now(self):
            return self.instant

    clock = Clock()
    original = Account.set_password

    def slow_hash(self, raw):
        original(self, raw)
        clock.instant = source[1].expires_at

    monkeypatch.setattr(Account, "set_password", slow_hash)
    before = snapshot()
    with pytest.raises(InvalidPasswordReset):
        consume(source, operation=OperationContext.start(clock=clock))
    assert snapshot() == before


def test_module_writes_require_coordinator_transaction(source):
    before = snapshot()
    from modules.identity.contracts.password_reset import PasswordResetPolicy

    with pytest.raises(RuntimeError, match="transacción"):
        service.identity_commands.request_password_reset(
            email=source[0].email,
            policy=PasswordResetPolicy(),
            operation=context(),
        )
    with pytest.raises(RuntimeError, match="transacción"):
        service.identity_commands.consume_password_reset(
            claims=signer().verify(source[2]),
            new_password=NEW_PASSWORD,
            signer=signer(),
            operation=context(),
        )
    assert snapshot() == before


def test_cli_sends_real_template_only_in_memory_and_no_secret_is_persisted(
    source, settings, monkeypatch
):
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = "https://entrepares.example.invalid"
    settings.PASSWORD_RESET_PUBLIC_ORIGIN = ""
    settings.PASSWORD_RESET_SIGNING_KEYS = {"v1": SECRET}
    settings.PASSWORD_RESET_ACTIVE_KEY_VERSION = "v1"
    monkeypatch.setattr(
        "modules.notifications.management.commands.deliver_outbox.SystemClock",
        lambda: FixedClock(NOW),
    )
    output = StringIO()
    call_command("deliver_outbox", limit=1, stdout=output)
    assert len(mail.outbox) == 1 and mail.outbox[0].to == [source[0].email]
    link = next(line for line in mail.outbox[0].body.splitlines() if line.startswith("https://"))
    parsed = urlsplit(link)
    assert parsed.path == "/nueva-contrasena" and parsed.query == ""
    token = parse_qs(parsed.fragment)["token"][0]
    assert signer().verify(token).challenge_id == source[1].pk
    assert source[0].email not in output.getvalue() and token not in output.getvalue()
    for row in (
        list(AuditEvent.objects.values())
        + list(OutboxMessage.objects.values())
        + list(DeliveryAttempt.objects.values())
    ):
        assert token not in str(row) and SECRET not in str(row) and PASSWORD not in str(row)
    consume(source, token=token)


def test_bad_config_does_not_claim_or_mutate_outbox(source, settings):
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = "https://entrepares.example.invalid"
    settings.PASSWORD_RESET_PUBLIC_ORIGIN = "https://wrong.invalid?"
    before = snapshot()
    with pytest.raises(CommandError):
        call_command("deliver_outbox", limit=1, stdout=StringIO())
    assert snapshot() == before and not DeliveryAttempt.objects.exists()


@pytest.mark.parametrize(
    "mode",
    [
        "double-consume",
        "first-rollback",
        "expiry-wait",
        "address-change",
        "password-change",
        "request-invalidation",
        "different-token",
    ],
)
def test_real_account_lock_serializes_consumption_and_rereads_state(source, mode):
    account, challenge, _ = source
    second_token = source[2]
    if mode == "different-token":
        another = EmailChallenge.objects.create(
            account=account,
            purpose="password_reset",
            email_snapshot=account.email,
            key_version="v1",
            created_at=NOW,
            expires_at=NOW + timedelta(minutes=20),
        )
        second_token = token_for(another)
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
                    if mode in ("double-consume", "first-rollback", "different-token"):
                        consume(source)
                    elif mode == "request-invalidation":
                        request(account, NOW + timedelta(minutes=2))
                    else:
                        Account.objects.select_for_update().get(pk=account.pk)
                        if mode == "address-change":
                            Account.objects.filter(pk=account.pk).update(
                                email="changed@example.invalid"
                            )
                        if mode == "password-change":
                            Account.objects.filter(pk=account.pk).update(
                                password=make_password("Changed#17-Secret-Test")
                            )
                    held.set()
                    assert release.wait(10)
                    if mode == "first-rollback":
                        raise RuntimeError("synthetic rollback")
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
                consume(source, token=second_token, operation=OperationContext.start(clock=clock))
                return True
            except InvalidPasswordReset:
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
            if mode == "expiry-wait":
                clock.instant = challenge.expires_at
        finally:
            release.set()
        assert a.result(timeout=15) != pid
        assert b.result(timeout=15) == (mode == "first-rollback")
