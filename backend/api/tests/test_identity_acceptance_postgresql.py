"""CT01/CT10 sobre rutas publicadas, cola real y correo en memoria; datos sintéticos."""

import json
from datetime import timedelta
from io import StringIO
from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.db import connection
from django.test import Client
from django.utils import timezone

from modules.academics.models import Institution, InstitutionalDomain, PersonalVerification
from modules.access.models import Capability, Grant
from modules.audit.models import AuditEvent
from modules.identity.contracts.recovery import PROCEDURE
from modules.identity.models import Account, EmailChallenge, IdentityRateBucket, RecoveryRequest
from modules.notifications.models import DeliveryAttempt, OutboxMessage
from modules.profiles.models import Profile

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]
PREFIX = "/api/v1/"
REGISTER = PREFIX + "auth/register/"
LOGIN = PREFIX + "auth/login/"
LOGOUT = PREFIX + "auth/logout/"
ME = PREFIX + "me/"
ACCESS = PREFIX + "me/access/"
CONFIRM = PREFIX + "auth/email-confirmations/consume/"
REQUEST_CONFIRM = PREFIX + "me/email-confirmations/"
RESET = PREFIX + "auth/password-resets/consume/"
REQUEST_RESET = PREFIX + "auth/password-resets/"
INTAKE = PREFIX + "auth/recovery-requests/"
QUEUE = PREFIX + "administration/recovery-requests/"
PASSWORD = "  Sintetica-CT01-CT10-Mar-4827  "
NEW_PASSWORD = "  Sintetica-CT10-Ciencia-7519  "
ADDRESS = "student@synthetic.example.invalid"
REPLY = "new-synthetic@example.invalid"
SECRET = "synthetic-acceptance-t11-only-" + "x" * 64


class ScenarioClock:
    def __init__(self):
        self.instant = timezone.now()

    def now(self):
        return self.instant


@pytest.fixture
def scenario(settings, monkeypatch, mailoutbox):
    settings.ROOT_URLCONF = "config.urls"
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.DEFAULT_FROM_EMAIL = "no-reply@synthetic.example.invalid"
    settings.EMAIL_CONFIRMATION_SIGNING_KEYS = {"v1": SECRET}
    settings.EMAIL_CONFIRMATION_ACTIVE_KEY_VERSION = "v1"
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = "https://entrepares.example.invalid"
    settings.EMAIL_CONFIRMATION_DOMAIN_PROCEDURE = ""
    settings.PASSWORD_RESET_SIGNING_KEYS = {"v1": SECRET}
    settings.PASSWORD_RESET_ACTIVE_KEY_VERSION = "v1"
    settings.PASSWORD_RESET_PUBLIC_ORIGIN = "https://entrepares.example.invalid"
    settings.IDENTITY_LIMITS_SECRET = SECRET
    settings.IDENTITY_LIMITS_OVERRIDES = "{}"
    settings.IDENTITY_TRUSTED_PROXY_NETWORKS = []
    settings.RECOVERY_PROCEDURE = PROCEDURE
    settings.RECOVERY_TRUSTED_ROOT_IDS = []
    settings.ACCESS_TRUSTED_ROOT_IDS = []
    settings.ACCESS_POLICY_REFERENCES = "{}"
    settings.ACCESS_ALLOWED_AUDIT_TYPES = []
    clock = ScenarioClock()
    monkeypatch.setattr("api.context.SystemClock", lambda: clock)
    monkeypatch.setattr(
        "modules.notifications.management.commands.deliver_outbox.SystemClock", lambda: clock
    )
    return clock, mailoutbox


def browser():
    return Client(enforce_csrf_checks=True)


def csrf(client):
    response = client.get(PREFIX + "auth/csrf/")
    assert response.status_code == 200
    return response.json()["csrf_token"]


def post(client, url, body, **headers):
    headers.setdefault("HTTP_X_CSRFTOKEN", csrf(client))
    return client.post(url, body, content_type="application/json", **headers)


def problem(response, code, status):
    assert response.status_code == status, response.content
    assert response.json()["code"] == code
    assert set(response.json()) == {"code", "message", "fields", "request_id"}
    assert response["X-Request-ID"] == response.json()["request_id"]
    assert response["Cache-Control"] == "no-store"


def register(client, email=ADDRESS):
    response = post(client, REGISTER, {"email": email, "password": PASSWORD})
    assert response.status_code == 202 and set(response.json()) == {"message"}
    return Account.objects.get(email=email)


def login(client, email=ADDRESS, password=PASSWORD):
    response = post(client, LOGIN, {"email": email, "password": password})
    assert response.status_code == 200, response.content
    assert set(response.json()) == {"account", "csrf_token"}
    return response


def deliver(mailbox, *, accepted=1):
    assert not connection.in_atomic_block
    before = len(mailbox)
    output = StringIO()
    call_command("deliver_outbox", limit=10, stdout=output)
    counts = json.loads(output.getvalue())
    assert counts.get("accepted", 0) == accepted
    assert len(mailbox) == before + accepted
    assert ADDRESS not in output.getvalue() and SECRET not in output.getvalue()
    assert "token=" not in output.getvalue()
    return mailbox[-1] if accepted else None


def email_token(message, path):
    link = next(line for line in message.body.splitlines() if line.startswith("https://"))
    url = urlsplit(link)
    assert url.netloc == "entrepares.example.invalid" and url.path == path and not url.query
    token = parse_qs(url.fragment)["token"][0]
    persisted = str(list(OutboxMessage.objects.values()))
    persisted += str(list(DeliveryAttempt.objects.values())) + str(
        list(AuditEvent.objects.values())
    )
    assert token not in persisted and SECRET not in persisted
    return token


def snapshot():
    # El contador técnico es duradero y se verifica aparte; no forma parte del
    # rollback del caso de negocio. Los otros propietarios sí deben revertirse.
    return tuple(
        tuple(model.objects.order_by("pk").values())
        for model in (
            Account,
            Profile,
            EmailChallenge,
            RecoveryRequest,
            PersonalVerification,
            Grant,
            OutboxMessage,
            DeliveryAttempt,
            AuditEvent,
            Session,
        )
    )


def domain(clock):
    curator = Account.objects.create_user("curator-synthetic@example.invalid")
    institution = Institution.objects.create(
        name="Institución sintética CT10", kind="university", origin="curated"
    )
    return InstitutionalDomain.objects.create(
        institution=institution,
        domain_ascii="synthetic.example.invalid",
        status="recognized",
        evidence_reference="synthetic-test-only-reference",
        decided_by=curator,
        decided_at=clock.now() - timedelta(days=1),
    )


def reviewer(settings, clock):
    person = Account.objects.create_user("reviewer-synthetic@example.invalid", PASSWORD)
    capability = Capability.objects.create(
        code="identity.recovery.review", description="Capacidad sintética CT10", is_delegable=False
    )
    root = Grant.objects.create(
        account=person,
        capability=capability,
        scope_kind="global",
        source="bootstrap",
        granted_by=person,
        valid_from=clock.now() - timedelta(days=1),
    )
    settings.RECOVERY_TRUSTED_ROOT_IDS = [str(root.pk)]
    client = browser()
    login(client, person.email)
    return person, root, client


def intake(client, email=ADDRESS):
    response = post(
        client,
        INTAKE,
        {"claimed_email": email, "reply_contact": REPLY, "statement": "Alegación sintética CT10."},
    )
    assert response.status_code == 202 and set(response.json()) == {"message"}
    return RecoveryRequest.objects.latest("created_at")


def test_ct01_register_queue_mail_confirm_session_rotation_and_logout(scenario):
    _, mailbox = scenario
    client = browser()
    original_csrf = csrf(client)
    register(client)
    assert not Profile.objects.exists() and not Session.objects.exists() and not mailbox
    assert OutboxMessage.objects.get().status == "pending"
    message = deliver(mailbox)
    assert message.to == [ADDRESS]
    token = email_token(message, "/confirmar-correo")
    response = post(client, CONFIRM, {"token": token})
    assert response.status_code == 200 and response.json() == {
        "email_confirmed": True,
        "personal_verified": False,
        "automatic_verification_applied": False,
    }
    problem(client.get(ME), "AUTH_REQUIRED", 403)
    response = login(client)
    assert response.json()["csrf_token"] != original_csrf
    before = snapshot()
    problem(post(client, LOGOUT, {}, HTTP_X_CSRFTOKEN=original_csrf), "CSRF_FAILED", 403)
    assert snapshot() == before
    assert client.get(ME).json()["email_confirmed"] is True
    assert client.get(ACCESS).json()["personal_verified"] is False
    assert post(client, LOGOUT, {}).status_code == 204
    problem(client.get(ME), "AUTH_REQUIRED", 403)
    assert not Session.objects.exists() and not PersonalVerification.objects.exists()


@pytest.mark.parametrize("mode", ["no-cookie", "missing", "wrong", "origin"])
def test_ct01_all_published_identity_mutations_reject_csrf_before_changes(scenario, settings, mode):
    clock, _ = scenario
    register(browser())
    record = intake(browser())
    _, _, client = reviewer(settings, clock)
    token = csrf(client)
    before = snapshot()
    counters = tuple(IdentityRateBucket.objects.order_by("key").values())
    cases = (
        (REGISTER, {"email": "new-synthetic@example.invalid", "password": PASSWORD}),
        (LOGIN, {"email": ADDRESS, "password": PASSWORD}),
        (REQUEST_CONFIRM, {}),
        (CONFIRM, {"token": "synthetic-invalid-token"}),
        (REQUEST_RESET, {"email": ADDRESS}),
        (RESET, {"token": "synthetic-invalid-token", "new_password": NEW_PASSWORD}),
        (INTAKE, {"claimed_email": ADDRESS, "reply_contact": REPLY, "statement": "Sintética"}),
        (f"{QUEUE}{record.pk}/decision/", {"decision": "approved", "reason": "Sintética"}),
    )
    for url, body in cases:
        actor = browser() if mode == "no-cookie" else client
        headers = {} if mode == "missing" else {"HTTP_X_CSRFTOKEN": token}
        if mode == "wrong":
            headers["HTTP_X_CSRFTOKEN"] = "x" * 64
        if mode == "origin":
            headers["HTTP_ORIGIN"] = "https://foreign.example.invalid"
        response = actor.post(url, body, content_type="application/json", **headers)
        problem(response, "CSRF_FAILED", 403)
        assert snapshot() == before
        assert tuple(IdentityRateBucket.objects.order_by("key").values()) == counters


@pytest.mark.parametrize(
    "recognized,procedure,expected",
    [(False, False, False), (True, False, False), (True, True, True)],
)
def test_ct10_email_backing_is_only_for_the_link_target_and_exact_procedure(
    scenario, settings, recognized, procedure, expected
):
    clock, mailbox = scenario
    target = register(browser())
    token = email_token(deliver(mailbox), "/confirmar-correo")
    viewer = browser()
    register(viewer, "viewer@other.example.invalid")
    login(viewer, "viewer@other.example.invalid")
    if recognized:
        domain(clock)
    if procedure:
        settings.EMAIL_CONFIRMATION_DOMAIN_PROCEDURE = "synthetic-CT10-PB03"
    response = post(viewer, CONFIRM, {"token": token})
    assert response.status_code == 200 and response.json()["personal_verified"] is expected
    own = viewer.get(ME).json()
    assert own["id"] != str(target.pk) and own["personal_verified"] is False
    assert own["email_confirmed"] is False
    assert viewer.get(ACCESS).json()["personal_verified"] is False
    assert PersonalVerification.objects.filter(account=target).count() == int(expected)
    assert not Grant.objects.exists()


@pytest.mark.parametrize(
    "mode",
    [
        "expired-confirm",
        "replayed-confirm",
        "expired-reset",
        "replayed-reset",
        "confirmation-as-reset",
        "reset-as-confirmation",
    ],
)
def test_ct10_delivered_links_reject_expiry_replay_and_other_purpose_without_effects(
    scenario, mode
):
    clock, mailbox = scenario
    client = browser()
    register(client)
    confirmation = email_token(deliver(mailbox), "/confirmar-correo")
    assert post(client, REQUEST_RESET, {"email": ADDRESS}).status_code == 202
    reset = email_token(deliver(mailbox), "/nueva-contrasena")
    if mode == "replayed-confirm":
        assert post(client, CONFIRM, {"token": confirmation}).status_code == 200
    if mode == "replayed-reset":
        assert (
            post(client, RESET, {"token": reset, "new_password": NEW_PASSWORD}).status_code == 204
        )
    if mode.startswith("expired-"):
        purpose = "email_confirmation" if mode.endswith("confirm") else "password_reset"
        clock.instant = EmailChallenge.objects.get(purpose=purpose).expires_at
    url, body = (
        (CONFIRM, {"token": confirmation})
        if mode.endswith("confirm")
        else (RESET, {"token": reset, "new_password": NEW_PASSWORD})
    )
    if mode == "confirmation-as-reset":
        url, body = RESET, {"token": confirmation, "new_password": NEW_PASSWORD}
    if mode == "reset-as-confirmation":
        url, body = CONFIRM, {"token": reset}
    before = snapshot()
    problem(post(client, url, body), "STATE_CONFLICT", 409)
    assert snapshot() == before


def test_ct10_manual_intake_review_mail_and_recovery_never_give_reviewer_target_session(
    scenario, settings
):
    clock, mailbox = scenario
    target_client = browser()
    target = register(target_client)
    deliver(mailbox)
    login(target_client)
    record = intake(browser())
    assert record.account_id is None and record.status == "pending"
    person, _, review_client = reviewer(settings, clock)
    assert review_client.get(QUEUE).status_code == 200
    target_before = target.password
    response = post(
        review_client,
        f"{QUEUE}{record.pk}/decision/",
        {
            "decision": "approved",
            "reason": "Identidad y control del nuevo correo comprobados solo en este escenario sintético.",
        },
    )
    assert response.status_code == 200 and response.json()["status"] == "approved"
    assert "token" not in response.content.decode() and "password" not in response.content.decode()
    assert review_client.get(ME).json()["id"] == str(person.pk)
    target.refresh_from_db()
    assert (
        target.email == REPLY
        and target.password != target_before
        and not target.check_password(PASSWORD)
    )
    problem(target_client.get(ME), "AUTH_REQUIRED", 403)
    message = deliver(mailbox)
    assert message.to == [REPLY]
    token = email_token(message, "/nueva-contrasena")
    recipient = browser()
    assert post(recipient, RESET, {"token": token, "new_password": NEW_PASSWORD}).status_code == 204
    problem(recipient.get(ME), "AUTH_REQUIRED", 403)
    login(recipient, REPLY, NEW_PASSWORD)
    own = recipient.get(ME).json()
    assert (
        own["id"] == str(target.pk) and not own["personal_verified"] and not own["email_confirmed"]
    )
    assert review_client.get(ME).json()["id"] == str(person.pk)


def test_ct10_intake_does_not_assert_review_availability_and_staff_has_no_implicit_authority(
    scenario, settings
):
    clock, _ = scenario
    register(browser())
    settings.RECOVERY_PROCEDURE = ""
    record = intake(browser())
    person, _, client = reviewer(settings, clock)
    before = snapshot()
    problem(client.get(QUEUE), "POLICY_NOT_CONFIGURED", 503)
    assert snapshot() == before and record.account_id is None
    settings.RECOVERY_PROCEDURE = PROCEDURE
    settings.RECOVERY_TRUSTED_ROOT_IDS = []
    Account.objects.filter(pk=person.pk).update(is_staff=True, is_superuser=True)
    problem(client.get(QUEUE), "FORBIDDEN", 403)
    assert record.status == "pending" and not PersonalVerification.objects.exists()


@pytest.mark.parametrize("flow", ["register", "confirm", "reset", "recovery"])
def test_ct_atomic_fault_reverts_business_owners_but_not_attempt_admission(
    scenario, settings, monkeypatch, caplog, flow
):
    clock, mailbox = scenario
    client = browser()
    url, body = REGISTER, {"email": ADDRESS, "password": PASSWORD}
    module = "application.identity.registration.notification_commands.enqueue_initial_confirmation"
    if flow != "register":
        register(client)
        confirmation = email_token(deliver(mailbox), "/confirmar-correo")
        if flow == "confirm":
            domain(clock)
            settings.EMAIL_CONFIRMATION_DOMAIN_PROCEDURE = "synthetic-CT10-PB03"
            url, body = CONFIRM, {"token": confirmation}
            module = "application.identity.confirmation.audit_commands.append_event"
        elif flow == "reset":
            login(client)
            assert post(client, REQUEST_RESET, {"email": ADDRESS}).status_code == 202
            token = email_token(deliver(mailbox), "/nueva-contrasena")
            url, body = RESET, {"token": token, "new_password": NEW_PASSWORD}
            module = "application.identity.password_reset.audit_commands.append_event"
        else:
            record = intake(browser())
            _, _, client = reviewer(settings, clock)
            url, body = (
                f"{QUEUE}{record.pk}/decision/",
                {"decision": "approved", "reason": "Atestación sintética."},
            )
            module = "application.identity.recovery._audit"
    from importlib import import_module

    parts = module.split(".")
    package = import_module(".".join(parts[:3]))
    for part in parts[3:-1]:
        package = getattr(package, part)
    attribute = parts[-1]
    original = getattr(package, attribute)

    def fault(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("PRIVATE-SYNTHETIC-CT10-FAULT")

    before = snapshot()
    charged_before = sum(IdentityRateBucket.objects.values_list("used", flat=True))
    monkeypatch.setattr(package, attribute, fault)
    response = post(client, url, body)
    problem(response, "INTERNAL_ERROR", 500)
    assert snapshot() == before
    assert sum(IdentityRateBucket.objects.values_list("used", flat=True)) > charged_before
    assert "PRIVATE-SYNTHETIC-CT10-FAULT" not in response.content.decode() + caplog.text
    if flow == "reset":
        assert client.get(ME).status_code == 200


@pytest.mark.parametrize("mode", ["expired", "address-changed", "invalidated"])
def test_ct10_queue_never_sends_a_stale_confirmation_or_redirects_it(scenario, mode):
    clock, mailbox = scenario
    account = register(browser())
    challenge = EmailChallenge.objects.get()
    if mode == "expired":
        clock.instant = challenge.expires_at
    elif mode == "address-changed":
        Account.objects.filter(pk=account.pk).update(email=REPLY)
    else:
        EmailChallenge.objects.filter(pk=challenge.pk).update(invalidated_at=clock.now())
    deliver(mailbox, accepted=0)
    assert OutboxMessage.objects.get().status == "cancelled" and not mailbox
    assert DeliveryAttempt.objects.get().result == "failed"


def test_ct10_exhausted_reset_budget_does_not_add_intentions_or_invalidate_the_delivered_link(
    scenario, settings
):
    _, mailbox = scenario
    settings.IDENTITY_LIMITS_OVERRIDES = '{"reset_request":[100,600,1,600]}'
    client = browser()
    register(client)
    deliver(mailbox)
    assert post(client, REQUEST_RESET, {"email": ADDRESS}).status_code == 202
    before = snapshot()
    response = post(client, REQUEST_RESET, {"email": ADDRESS})
    problem(response, "THROTTLED", 429)
    assert int(response["Retry-After"]) >= 1 and ADDRESS not in response.content.decode()
    assert snapshot() == before
    token = email_token(deliver(mailbox), "/nueva-contrasena")
    assert post(client, RESET, {"token": token, "new_password": NEW_PASSWORD}).status_code == 204
