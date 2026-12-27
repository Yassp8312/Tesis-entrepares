"""Sesiones de servidor y CSRF reales; únicamente identidades sintéticas."""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from queue import Queue
from threading import Event
from time import monotonic
from uuid import UUID

import pytest
from django.conf import settings
from django.contrib.auth.hashers import PBKDF2PasswordHasher
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session
from django.db import DatabaseError, connection, connections, transaction
from django.test import Client
from django.urls import include, path
from django.utils import timezone
from rest_framework.permissions import AllowAny

from api.v1.sessions import LoginView
from modules.academics.models import AcademicScope, Institution, PersonalVerification
from modules.access.contracts import Action
from modules.access.models import Capability, Grant
from modules.audit import commands as audit_commands
from modules.audit.models import AuditEvent
from modules.identity.models import Account, EmailChallenge
from modules.identity.selectors import lock_account_states
from modules.moderation.models import Decision, Measure, Report, Restriction
from modules.profiles.models import Profile
from modules.publications.models import Publication

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db]
NOW = datetime(2026, 11, 8, 12, tzinfo=UTC)
PASSWORD = "  Sintética#72-Ciencia#Mar  "
ADDRESS = "Persona@Example.invalid"
CSRF = "/api/v1/auth/csrf/"
LOGIN = "/api/v1/auth/login/"
LOGOUT = "/api/v1/auth/logout/"
ME = "/api/v1/me/"


class LoginTestView(LoginView):
    permission_classes = [AllowAny]


urlpatterns = [
    path("api/v1/auth/login/", LoginTestView.as_view()),
    path("api/v1/_tests/closed-login/", LoginView.as_view()),
    path("api/v1/", include("api.v1.urls")),
]


@pytest.fixture
def browser(settings):
    settings.ROOT_URLCONF = __name__
    return Client(enforce_csrf_checks=True)


@pytest.fixture
def account():
    return Account.objects.create_user(ADDRESS, PASSWORD)


def token(browser, **options):
    response = browser.get(CSRF, **options)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"csrf_token"} and len(body["csrf_token"]) == 64
    return body["csrf_token"]


def login(browser, csrf=None, **kwargs):
    values = kwargs.pop("values", {"email": ADDRESS.swapcase(), "password": PASSWORD})
    csrf = csrf or token(browser)
    return browser.post(
        LOGIN, values, content_type="application/json", HTTP_X_CSRFTOKEN=csrf, **kwargs
    )


def assert_problem(response, code, status):
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"code", "message", "fields", "request_id"} and body["code"] == code
    assert str(UUID(body["request_id"])) == response["X-Request-ID"]
    assert response["Cache-Control"] == "no-store"
    return body


def snapshot(account):
    return (
        Account.objects.filter(pk=account.pk).values().get(),
        tuple(Session.objects.order_by("pk").values()),
        tuple(AuditEvent.objects.order_by("pk").values()),
    )


def test_production_csrf_is_masked_not_a_session_and_does_not_rotate_existing_secret(browser):
    first = token(browser)
    secret = browser.cookies[settings.CSRF_COOKIE_NAME].value
    second = token(browser)
    assert len(secret) == 32 and secret not in (first, second)
    assert first != second and browser.cookies[settings.CSRF_COOKIE_NAME].value == secret
    assert settings.SESSION_COOKIE_NAME not in browser.cookies
    assert (
        not Session.objects.exists()
        and not Account.objects.exists()
        and not AuditEvent.objects.exists()
    )


@pytest.mark.parametrize(
    "headers",
    [
        {"HTTP_ORIGIN": "null"},
        {"HTTP_ORIGIN": "https://foreign.example.invalid"},
        {"HTTP_SEC_FETCH_SITE": "cross-site"},
        {"HTTP_SEC_FETCH_SITE": "same-site"},
    ],
)
def test_csrf_bootstrap_rejects_cross_origin_without_issuing_a_cookie(browser, headers):
    assert_problem(browser.get(CSRF, **headers), "FORBIDDEN", 403)
    assert settings.CSRF_COOKIE_NAME not in browser.cookies
    assert not Session.objects.exists()


def test_csrf_bootstrap_checks_allowed_host_even_without_origin(browser):
    assert_problem(browser.get(CSRF, HTTP_HOST="foreign.example.invalid"), "VALIDATION_ERROR", 400)
    assert settings.CSRF_COOKIE_NAME not in browser.cookies
    assert not Session.objects.exists()


def test_login_rotates_anonymous_session_and_csrf_and_returns_only_account_self(browser, account):
    anonymous = browser.session
    anonymous["synthetic_preference"] = "preservable"
    anonymous.save()
    old_key, old_token = anonymous.session_key, token(browser)
    old_secret = browser.cookies[settings.CSRF_COOKIE_NAME].value
    result = login(browser, old_token)
    assert result.status_code == 200
    data = result.json()
    assert set(data) == {"account", "csrf_token"}
    assert data["account"] == {
        "id": str(account.pk),
        "email": ADDRESS,
        "email_confirmed": False,
        "personal_verified": False,
    }
    assert data["csrf_token"] != old_token and len(data["csrf_token"]) == 64
    assert browser.cookies[settings.CSRF_COOKIE_NAME].value != old_secret
    new_key = browser.cookies[settings.SESSION_COOKIE_NAME].value
    assert new_key != old_key and not Session.objects.filter(pk=old_key).exists()
    assert browser.session["synthetic_preference"] == "preservable"
    assert new_key not in result.content.decode() and PASSWORD not in result.content.decode()
    assert result["Cache-Control"] == "no-store"
    account.refresh_from_db()
    assert account.last_login is not None and not account.is_staff and not account.is_superuser
    event = AuditEvent.objects.get()
    assert event.action_code == "identity.session.login" and event.actor_account_id == account.pk
    assert event.correlation_id == UUID(result["X-Request-ID"])
    assert (
        not Profile.objects.exists()
        and not PersonalVerification.objects.exists()
        and not Grant.objects.exists()
    )
    assert browser.get(ME).json() == data["account"]


def test_login_of_the_same_user_always_rotates_the_session_identifier(browser, account):
    first = login(browser)
    old_key = browser.cookies[settings.SESSION_COOKIE_NAME].value
    second = login(browser, first.json()["csrf_token"])
    assert second.status_code == 200
    assert browser.cookies[settings.SESSION_COOKIE_NAME].value != old_key
    assert not Session.objects.filter(pk=old_key).exists() and Session.objects.count() == 1


def test_switching_accounts_flushes_private_data_from_the_previous_session(browser, account):
    other = Account.objects.create_user("other@example.invalid", PASSWORD)
    first = login(browser)
    original = browser.session
    original["private_from_first_account"] = "synthetic-only"
    original.save()
    second = login(
        browser, first.json()["csrf_token"], values={"email": other.email, "password": PASSWORD}
    )
    assert second.status_code == 200 and second.json()["account"]["id"] == str(other.pk)
    assert "private_from_first_account" not in browser.session
    assert browser.get(ME).json()["id"] == str(other.pk)


@pytest.mark.parametrize("case", ["missing", "inactive", "wrong-password"])
def test_invalid_credentials_are_uniform_without_a_session_or_audit(browser, account, case):
    values = {"email": ADDRESS, "password": PASSWORD}
    if case == "missing":
        values["email"] = "absent@example.invalid"
    elif case == "inactive":
        Account.objects.filter(pk=account.pk).update(is_active=False)
    else:
        values["password"] = "Otra#Contraseña#Sintética"
    before = snapshot(account)
    body = assert_problem(login(browser, values=values), "FORBIDDEN", 403)
    assert body["fields"] == [] and snapshot(account) == before
    assert ADDRESS not in body["message"] and PASSWORD not in body["message"]
    assert settings.SESSION_COOKIE_NAME not in browser.cookies


@pytest.mark.parametrize("target", [LOGIN, LOGOUT])
@pytest.mark.parametrize("failure", ["missing", "wrong", "foreign", "old-token"])
def test_invalid_csrf_never_changes_identity_sessions_audit_or_cookies(
    browser, account, target, failure
):
    previous_token = token(browser)
    signed_in = login(browser, previous_token)
    current = signed_in.json()["csrf_token"]
    before = snapshot(account)
    cookies_before = browser.cookies.output()
    headers = {"HTTP_X_CSRFTOKEN": current}
    if failure == "missing":
        headers = {}
    elif failure == "wrong":
        headers["HTTP_X_CSRFTOKEN"] = "x" * 64
    elif failure == "foreign":
        headers["HTTP_ORIGIN"] = "https://foreign.example.invalid"
    else:
        headers["HTTP_X_CSRFTOKEN"] = previous_token
    body = {"email": ADDRESS, "password": PASSWORD} if target == LOGIN else {}
    result = browser.post(target, body, content_type="application/json", **headers)
    assert_problem(result, "CSRF_FAILED", 403)
    assert snapshot(account) == before and browser.cookies.output() == cookies_before
    assert settings.SESSION_COOKIE_NAME not in result.cookies
    assert settings.CSRF_COOKIE_NAME not in result.cookies


def test_get_logout_is_not_a_mutation_and_valid_post_only_discards_the_current_session(
    browser, account
):
    signed_in = login(browser)
    other_browser = Client(enforce_csrf_checks=True)
    login(other_browser)
    first_key = browser.cookies[settings.SESSION_COOKIE_NAME].value
    second_key = other_browser.cookies[settings.SESSION_COOKIE_NAME].value
    before = snapshot(account)
    assert_problem(browser.get(LOGOUT), "METHOD_NOT_ALLOWED", 405)
    assert snapshot(account) == before and browser.get(ME).status_code == 200
    result = browser.post(
        LOGOUT, content_type="application/json", HTTP_X_CSRFTOKEN=signed_in.json()["csrf_token"]
    )
    assert result.status_code == 204 and result.content == b""
    assert not Session.objects.filter(pk=first_key).exists()
    assert (
        Session.objects.filter(pk=second_key).exists() and other_browser.get(ME).status_code == 200
    )
    assert (
        AuditEvent.objects.filter(
            action_code="identity.session.logout", actor_account=account
        ).count()
        == 1
    )
    assert Account.objects.filter(pk=account.pk).exists()
    assert_problem(browser.get(ME), "AUTH_REQUIRED", 403)


def test_logout_with_valid_csrf_also_works_without_a_session(browser):
    csrf = token(browser)
    for _ in range(2):
        response = browser.post(LOGOUT, content_type="application/json", HTTP_X_CSRFTOKEN=csrf)
        assert response.status_code == 204
    assert not Session.objects.exists() and not AuditEvent.objects.exists()


def test_password_change_invalidates_a_previous_session(browser, account):
    login(browser)
    account.set_password("Nueva#72-Privada#Sintética")
    account.save(update_fields=["password"])
    assert_problem(browser.get(ME), "AUTH_REQUIRED", 403)
    assert not Session.objects.exists()


def test_me_cannot_be_redirected_to_another_account_with_query_or_headers(browser, account):
    other = Account.objects.create_user("private-other@example.invalid")
    login(browser)
    result = assert_problem(browser.get(ME, {"id": str(other.pk)}), "VALIDATION_ERROR", 400)
    assert other.email not in str(result)
    actual = browser.get(ME, HTTP_X_ORGANIZATION_ID=str(other.pk), HTTP_X_ACCOUNT_ID=str(other.pk))
    assert actual.json()["id"] == str(account.pk) and actual.json()["email"] == ADDRESS


@pytest.mark.parametrize("target", [LOGIN, LOGOUT])
def test_audit_failure_restores_existing_session_and_private_cookies(
    browser, account, monkeypatch, target
):
    initial = login(browser)
    before, cookies_before = snapshot(account), browser.cookies.output()

    def fail(**kwargs):
        raise RuntimeError("synthetic-private-audit " + PASSWORD)

    monkeypatch.setattr(audit_commands, "append_event", fail)
    body = {"email": ADDRESS, "password": PASSWORD} if target == LOGIN else {}
    result = browser.post(
        target, body, content_type="application/json", HTTP_X_CSRFTOKEN=initial.json()["csrf_token"]
    )
    assert_problem(result, "INTERNAL_ERROR", 500)
    assert snapshot(account) == before and browser.cookies.output() == cookies_before
    assert PASSWORD not in result.content.decode()


@pytest.mark.parametrize("target", [LOGIN, LOGOUT])
def test_audit_failure_after_its_write_also_rolls_back(browser, account, monkeypatch, target):
    initial = login(browser)
    before = snapshot(account)
    original = audit_commands.append_event

    def fail(**kwargs):
        original(**kwargs)
        raise RuntimeError("fallo sintético tras auditoría")

    monkeypatch.setattr(audit_commands, "append_event", fail)
    body = {"email": ADDRESS, "password": PASSWORD} if target == LOGIN else {}
    assert_problem(
        browser.post(
            target,
            body,
            content_type="application/json",
            HTTP_X_CSRFTOKEN=initial.json()["csrf_token"],
        ),
        "INTERNAL_ERROR",
        500,
    )
    assert snapshot(account) == before


def test_final_session_save_failure_rolls_back_login_and_never_leaks_session_payload(
    browser, account, monkeypatch, caplog
):
    csrf = token(browser)
    cookies_before, before = browser.cookies.output(), snapshot(account)
    original = SessionStore.save
    failed_keys = []

    def fail_after_final_save(store, must_create=False):
        original(store, must_create=must_create)
        if not must_create and "_auth_user_id" in store:
            failed_keys.append(store.session_key)
            raise DatabaseError("private-session=" + store.session_key)

    monkeypatch.setattr(SessionStore, "save", fail_after_final_save)
    with caplog.at_level(logging.ERROR, logger="entrepares.api"):
        result = login(browser, csrf)
    assert_problem(result, "INTERNAL_ERROR", 500)
    assert failed_keys and snapshot(account) == before
    assert browser.cookies.output() == cookies_before
    output = result.content.decode() + " ".join(r.getMessage() for r in caplog.records)
    assert all(key not in output for key in failed_keys) and "private-session=" not in output


def test_failure_after_logout_flush_restores_the_cookie_and_the_committed_session(
    browser, account, monkeypatch
):
    initial = login(browser)
    before, cookies_before = snapshot(account), browser.cookies.output()
    original = SessionStore.flush

    def fail_after_flush(store):
        original(store)
        raise RuntimeError("fallo sintético tras vaciar sesión")

    with monkeypatch.context() as changes:
        changes.setattr(SessionStore, "flush", fail_after_flush)
        result = browser.post(
            LOGOUT,
            content_type="application/json",
            HTTP_X_CSRFTOKEN=initial.json()["csrf_token"],
        )
    assert_problem(result, "INTERNAL_ERROR", 500)
    assert snapshot(account) == before and browser.cookies.output() == cookies_before
    assert browser.get(ME).status_code == 200


@pytest.mark.parametrize("active", [True, False])
def test_native_password_rehash_is_committed_only_for_a_successful_login(browser, account, active):
    old_hash = PBKDF2PasswordHasher().encode(PASSWORD, "synthetic-only-salt", iterations=1)
    Account.objects.filter(pk=account.pk).update(password=old_hash, is_active=active)
    result = login(browser)
    account.refresh_from_db()
    if active:
        assert result.status_code == 200 and account.password != old_hash
        assert account.check_password(PASSWORD) and account.last_login is not None
    else:
        assert_problem(result, "FORBIDDEN", 403)
        assert account.password == old_hash and account.last_login is None
        assert not Session.objects.exists() and not AuditEvent.objects.exists()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("commit_happened", [False, True])
def test_commit_failure_withholds_cookies_and_does_not_claim_a_receipt(
    browser, account, monkeypatch, commit_happened
):
    csrf = token(browser)
    original = connection.commit

    def failing_commit():
        if commit_happened:
            original()
        raise DatabaseError("synthetic commit acknowledgement failure")

    with monkeypatch.context() as changes:
        changes.setattr(connection, "commit", failing_commit)
        result = login(browser, csrf)
    assert_problem(result, "INTERNAL_ERROR", 500)
    assert (
        settings.SESSION_COOKIE_NAME not in result.cookies
        and settings.CSRF_COOKIE_NAME not in result.cookies
    )
    assert bool(Session.objects.exists()) is commit_happened
    assert bool(AuditEvent.objects.exists()) is commit_happened
    # Incluso si el servidor confirmó antes de perder el acuse, no se reveló la
    # cookie de la sesión huérfana. No afirmar rollback de un commit ya ocurrido.
    assert_problem(browser.get(ME), "AUTH_REQUIRED", 403)


@pytest.mark.parametrize("configuration", ["missing-middleware", "non-db-engine"])
def test_mutations_fail_closed_without_the_supported_transaction_boundary(
    browser, account, settings, configuration
):
    if configuration == "missing-middleware":
        settings.MIDDLEWARE = [
            "django.contrib.sessions.middleware.SessionMiddleware"
            if name == "config.session_transactions.AtomicSessionMiddleware"
            else name
            for name in settings.MIDDLEWARE
        ]
    else:
        settings.SESSION_ENGINE = "django.contrib.sessions.backends.cache"
    assert_problem(login(browser), "POLICY_NOT_CONFIGURED", 503)
    account.refresh_from_db()
    assert (
        account.last_login is None
        and not Session.objects.exists()
        and not AuditEvent.objects.exists()
    )


def test_secure_cookie_attributes_and_json_never_expose_the_session_identifier(
    browser, account, settings
):
    settings.SESSION_COOKIE_SECURE = True
    settings.CSRF_COOKIE_SECURE = True
    csrf = token(browser, secure=True)
    response = login(browser, csrf, secure=True, HTTP_ORIGIN="https://testserver")
    assert response.status_code == 200
    cookie = response.cookies[settings.SESSION_COOKIE_NAME]
    assert cookie["secure"] and cookie["httponly"] and cookie["samesite"] == "Lax"
    assert response.cookies[settings.CSRF_COOKIE_NAME]["secure"]
    assert cookie.value not in response.content.decode()


def consumed_challenge(account, **changes):
    args = dict(
        account=account,
        purpose="email_confirmation",
        email_snapshot=account.email,
        key_version="v1",
        created_at=NOW - timedelta(hours=1),
        expires_at=NOW + timedelta(hours=1),
        consumed_at=NOW,
    )
    return EmailChallenge.objects.create(**{**args, **changes})


@pytest.mark.parametrize(
    "case,expected",
    [
        ("valid", True),
        ("pending", False),
        ("different-email", False),
        ("password-reset", False),
        ("sample", False),
        ("late", False),
        ("before-creation", False),
        ("future", False),
    ],
)
def test_email_confirmation_requires_valid_consumption_of_the_current_address(
    browser, account, case, expected
):
    changes = {
        "valid": {},
        "pending": {"consumed_at": None},
        "different-email": {"email_snapshot": "old@example.invalid"},
        "password-reset": {"purpose": "password_reset"},
        "sample": {"key_version": "sample-only"},
        "late": {"consumed_at": NOW + timedelta(hours=2)},
        "before-creation": {"consumed_at": NOW - timedelta(hours=2)},
        "future": {
            # Relativo al reloj real: una fecha fija deja de ser futura con el tiempo.
            "created_at": timezone.now() + timedelta(days=40),
            "expires_at": timezone.now() + timedelta(days=42),
            "consumed_at": timezone.now() + timedelta(days=41),
        },
    }[case]
    consumed_challenge(account, **changes)
    result = login(browser)
    assert result.status_code == 200
    assert result.json()["account"]["email_confirmed"] is expected
    assert result.json()["account"]["personal_verified"] is False


def test_confirmation_and_personal_backing_remain_independent_and_current(browser, account):
    institution = Institution.objects.create(
        name="Universidad sintética", kind="university", origin="curated"
    )
    scope = AcademicScope.objects.create(
        name="Ámbito sintético", institution=institution, kind="institution"
    )
    backing = PersonalVerification.objects.create(
        account=account,
        method="manual",
        academic_scope=scope,
        status="approved",
        evidence_reference="synthetic-only",
        decided_by=account,
        decided_at=NOW,
        decision_reason="Prueba sintética",
    )
    result = login(browser).json()["account"]
    assert result["personal_verified"] and not result["email_confirmed"]
    PersonalVerification.objects.filter(pk=backing.pk).update(status="withdrawn")
    consumed_challenge(account)
    result = browser.get(ME).json()
    assert result["email_confirmed"] and not result["personal_verified"]
    Account.objects.filter(pk=account.pk).update(email="changed@example.invalid")
    changed = browser.get(ME).json()
    assert changed["email"] == "changed@example.invalid" and not changed["email_confirmed"]


def test_product_ban_does_not_block_login_or_own_identity(browser, account):
    publication = Publication.objects.create(
        kind="news", title="Prueba", body="Prueba", owner_account=account, author=account
    )
    report = Report.objects.create(
        reported_by=account, publication=publication, reason="Motivo sintético"
    )
    decision = Decision.objects.create(
        report=report,
        decided_by=account,
        outcome="violation",
        reason="Prueba sintética",
        content_action="none",
    )
    measure = Measure.objects.create(
        account=account, source_decision=decision, kind="ban", starts_at=NOW
    )
    capability = Capability.objects.create(
        code=Action.PROFILE_SELF_MANAGE.value, description="Capacidad sintética"
    )
    Restriction.objects.create(measure=measure, capability=capability, context_kind="personal")
    assert login(browser).status_code == 200 and browser.get(ME).status_code == 200


def test_superuser_flag_does_not_create_verification_or_appear_as_product_authority(
    browser, account
):
    Account.objects.filter(pk=account.pk).update(is_staff=True, is_superuser=True)
    response = login(browser)
    assert response.status_code == 200
    own = response.json()["account"]
    assert set(own) == {"id", "email", "email_confirmed", "personal_verified"}
    assert not own["personal_verified"] and not Grant.objects.exists()


def test_default_login_stays_closed_and_production_only_exposes_completed_routes(browser, settings):
    csrf = token(browser)
    assert_problem(
        browser.post(
            "/api/v1/_tests/closed-login/",
            {"email": ADDRESS, "password": PASSWORD},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        ),
        "FORBIDDEN",
        403,
    )
    settings.ROOT_URLCONF = "config.urls"
    actual = Client(enforce_csrf_checks=True)
    assert token(actual)
    assert_problem(actual.post(LOGIN, content_type="application/json"), "CSRF_FAILED", 403)
    assert_problem(actual.get(ME), "AUTH_REQUIRED", 403)
    assert (
        actual.post(
            LOGOUT, content_type="application/json", HTTP_X_CSRFTOKEN=token(actual)
        ).status_code
        == 204
    )


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("change", ["password", "inactive"])
def test_waiting_login_authenticates_only_after_reading_the_committed_account(
    browser, account, change
):
    held, release = Event(), Event()
    waiting = Queue()
    csrf = token(browser)

    def holder():
        try:
            with transaction.atomic():
                lock_account_states(account_ids=(account.pk,))
                held.set()
                assert release.wait(10)
                current = Account.objects.get(pk=account.pk)
                if change == "password":
                    current.set_password("Cambio#93-Sintético#Nuevo")
                    current.save(update_fields=["password"])
                else:
                    Account.objects.filter(pk=current.pk).update(is_active=False)
        finally:
            connections.close_all()

    def waiter():
        try:
            assert held.wait(8)
            with connection.cursor() as cursor:
                cursor.execute("SET lock_timeout='12s'")
                cursor.execute("SELECT pg_backend_pid()")
                waiting.put(cursor.fetchone()[0])
            return login(browser, csrf)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(holder)
        second = pool.submit(waiter)
        pid = waiting.get(timeout=10)
        try:
            deadline, blocking = monotonic() + 8, []
            while monotonic() < deadline:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_blocking_pids(%s)", [pid])
                    blocking = cursor.fetchone()[0]
                if blocking:
                    break
                Event().wait(0.01)
            assert blocking, "Debe existir una espera real antes de autenticar."
        finally:
            release.set()
        first.result(timeout=15)
        response = second.result(timeout=15)
    assert_problem(response, "FORBIDDEN", 403)
    assert not Session.objects.exists() and not AuditEvent.objects.exists()
    account.refresh_from_db()
    assert account.last_login is None
