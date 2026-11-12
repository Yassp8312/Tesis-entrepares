"""Protecciones publicadas: cuotas duraderas, CSRF, privacidad y salida disponible."""

import json

import pytest
from django.test import Client

from application.identity import sessions
from application.tests.test_attempt_limits import SECRET
from application.tests.test_password_reset import PASSWORD
from modules.identity.models import Account, EmailChallenge, IdentityRateBucket
from modules.notifications.models import OutboxMessage

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]
LOGIN = "/api/v1/auth/login/"


@pytest.fixture
def browser(settings):
    settings.IDENTITY_LIMITS_SECRET = SECRET
    settings.IDENTITY_LIMITS_OVERRIDES = json.dumps(
        {
            "login": [100, 60, 2, 60],
            "register": [100, 60, 1, 60],
            "reset_request": [100, 60, 1, 60],
            "confirmation_consume": [100, 60, 1, 60],
            "reset_consume": [100, 60, 1, 60],
            "recovery_request": [100, 60, 1, 60],
        }
    )
    settings.IDENTITY_TRUSTED_PROXY_NETWORKS = []
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = "https://entrepares.example.invalid"
    settings.PASSWORD_RESET_PUBLIC_ORIGIN = "https://entrepares.example.invalid"
    return Client(enforce_csrf_checks=True)


def headers(browser):
    return {"HTTP_X_CSRFTOKEN": browser.get("/api/v1/auth/csrf/").json()["csrf_token"]}


def post(browser, url, body, **kwargs):
    return browser.post(url, body, content_type="application/json", **headers(browser), **kwargs)


def assert_limited(response):
    assert response.status_code == 429, response.content
    assert response.json()["code"] == "THROTTLED"
    assert int(response["Retry-After"]) >= 1
    assert response["Cache-Control"] == "no-store"
    assert set(response.json()) == {"code", "message", "fields", "request_id"}


def test_failed_login_attempts_survive_session_transaction_rollback_and_use_uniform_errors(browser):
    address = "missing-synthetic@example.invalid"
    body = {"email": address, "password": PASSWORD}
    assert post(browser, LOGIN, body).status_code == 403
    assert post(browser, LOGIN, body).status_code == 403
    result = post(browser, LOGIN, body)
    assert_limited(result)
    assert address not in result.content.decode() and PASSWORD not in result.content.decode()
    assert sorted(IdentityRateBucket.objects.values_list("used", flat=True)) == [2, 3, 3]
    assert not Account.objects.exists()


def test_csrf_and_cross_origin_reject_before_counting(browser):
    body = {"email": "synthetic@example.invalid", "password": PASSWORD}
    for extra in ({}, {**headers(browser), "HTTP_ORIGIN": "https://foreign.example.invalid"}):
        response = browser.post(LOGIN, body, content_type="application/json", **extra)
        assert response.status_code == 403 and response.json()["code"] == "CSRF_FAILED"
    assert not IdentityRateBucket.objects.exists()


def test_malformed_body_is_charged_to_source_before_parsing(browser, settings):
    settings.IDENTITY_LIMITS_OVERRIDES = '{"global_ip":[1,60]}'
    csrf = headers(browser)
    first = browser.post(LOGIN, '{"bad"', content_type="application/json", **csrf)
    assert first.status_code == 400
    assert_limited(browser.post(LOGIN, '{"bad"', content_type="application/json", **csrf))


def test_oversized_identity_json_is_rejected_before_parsing_even_for_an_authenticated_account(
    browser,
):
    account = Account.objects.create_user("size-synthetic@example.invalid", PASSWORD)
    browser.force_login(account)
    response = browser.post(
        "/api/v1/me/email-confirmations/",
        '"' + "x" * 65536 + '"',
        content_type="application/json",
        **headers(browser),
    )
    assert response.status_code == 400 and response.json()["code"] == "VALIDATION_ERROR"
    assert not EmailChallenge.objects.exists()
    assert sorted(IdentityRateBucket.objects.values_list("used", flat=True)) == [1, 1]


def test_case_variants_share_budget_and_duplicate_registration_does_not_send_again(browser):
    body = {"email": "Case-Synthetic@Example.invalid", "password": PASSWORD}
    assert post(browser, "/api/v1/auth/register/", body).status_code == 202
    result = post(browser, "/api/v1/auth/register/", {**body, "email": body["email"].swapcase()})
    assert_limited(result)
    assert Account.objects.count() == 1 and EmailChallenge.objects.count() == 1
    assert OutboxMessage.objects.count() == 1
    assert all(len(key) == 64 for key in IdentityRateBucket.objects.values_list("key", flat=True))


def test_published_login_rotates_session_and_exhaustion_preserves_existing_access(browser):
    account = Account.objects.create_user("login-synthetic@example.invalid", PASSWORD)
    body = {"email": account.email, "password": PASSWORD}
    first = post(browser, LOGIN, body)
    assert first.status_code == 200 and first.json()["account"]["id"] == str(account.pk)
    first_key = browser.session.session_key
    second = post(browser, LOGIN, body)
    assert second.status_code == 200 and browser.session.session_key != first_key
    current_key = browser.session.session_key
    assert_limited(post(browser, LOGIN, body))
    assert browser.session.session_key == current_key
    assert browser.get("/api/v1/me/").status_code == 200


def test_registration_uses_current_signing_version(browser, settings):
    settings.EMAIL_CONFIRMATION_SIGNING_KEYS = {"v2": SECRET}
    settings.EMAIL_CONFIRMATION_ACTIVE_KEY_VERSION = "v2"
    assert (
        post(
            browser,
            "/api/v1/auth/register/",
            {"email": "new-version@example.invalid", "password": PASSWORD},
        ).status_code
        == 202
    )
    assert EmailChallenge.objects.get().key_version == "v2"


@pytest.mark.parametrize(
    "path,body,first_status",
    [
        ("/api/v1/auth/password-resets/", {"email": "missing-synthetic@example.invalid"}, 202),
        ("/api/v1/auth/email-confirmations/consume/", {"token": "synthetic-invalid-token"}, 409),
        (
            "/api/v1/auth/password-resets/consume/",
            {"token": "synthetic-invalid-token", "new_password": PASSWORD},
            409,
        ),
        (
            "/api/v1/auth/recovery-requests/",
            {
                "claimed_email": "missing-synthetic@example.invalid",
                "reply_contact": "new-synthetic@example.invalid",
                "statement": "Solicitud sintética.",
            },
            202,
        ),
    ],
)
def test_all_public_identity_families_are_gated(browser, path, body, first_status):
    assert post(browser, path, body).status_code == first_status
    assert_limited(post(browser, path, body))


def test_untrusted_forwarded_header_does_not_change_budget(browser):
    body = {"email": "same-synthetic@example.invalid", "password": PASSWORD}
    assert post(browser, LOGIN, body, HTTP_X_FORWARDED_FOR="192.0.2.1").status_code == 403
    assert post(browser, LOGIN, body, HTTP_X_FORWARDED_FOR="192.0.2.2").status_code == 403
    assert_limited(post(browser, LOGIN, body, HTTP_X_FORWARDED_FOR="192.0.2.3"))


def test_logout_and_own_rights_are_available_even_when_identity_source_is_exhausted(
    browser, settings
):
    account = Account.objects.create_user("own-synthetic@example.invalid", PASSWORD)
    browser.force_login(account)
    settings.IDENTITY_LIMITS_OVERRIDES = '{"global_ip":[1,60]}'
    assert (
        post(
            browser, LOGIN, {"email": account.email, "password": "incorrect-synthetic"}
        ).status_code
        == 403
    )
    assert_limited(
        post(browser, LOGIN, {"email": account.email, "password": "incorrect-synthetic"})
    )
    assert browser.get("/api/v1/me/access/").status_code == 200
    assert post(browser, "/api/v1/auth/logout/", {}).status_code == 204


def test_business_failure_still_charges_and_is_not_reflected_in_logs(browser, monkeypatch, caplog):
    account = Account.objects.create_user("fault-synthetic@example.invalid", PASSWORD)
    secret = "PRIVATE-SYNTHETIC-IDENTITY-FAULT"

    def fail(**kwargs):
        raise RuntimeError(secret)

    monkeypatch.setattr(sessions.audit_commands, "append_event", fail)
    response = post(browser, LOGIN, {"email": account.email, "password": PASSWORD})
    assert response.status_code == 500
    assert secret not in response.content.decode() + caplog.text
    assert sorted(IdentityRateBucket.objects.values_list("used", flat=True)) == [1, 1, 1]


def test_unavailable_storage_fails_closed_without_identity_effect(browser, monkeypatch):
    from django.db import DatabaseError

    from modules.identity.commands import attempt_limits

    def fail(*args):
        raise DatabaseError("PRIVATE-SYNTHETIC-DB-ERROR")

    monkeypatch.setattr(attempt_limits, "_reserve", fail)
    response = post(
        browser,
        "/api/v1/auth/register/",
        {"email": "unavailable@example.invalid", "password": PASSWORD},
    )
    assert response.status_code == 503 and response.json()["code"] == "SERVICE_UNAVAILABLE"
    assert not Account.objects.exists() and not IdentityRateBucket.objects.exists()
    assert "PRIVATE" not in response.content.decode()


def test_authenticated_confirmation_uses_account_budget_across_sources(browser, settings):
    account = Account.objects.create_user("confirm-synthetic@example.invalid", PASSWORD)
    browser.force_login(account)
    settings.IDENTITY_LIMITS_OVERRIDES = '{"confirmation_request":[100,60,1,60]}'
    url = "/api/v1/me/email-confirmations/"
    assert post(browser, url, {}).status_code == 202
    assert_limited(post(browser, url, {}, REMOTE_ADDR="192.0.2.88"))
    assert EmailChallenge.objects.count() == 1


def test_authorized_recovery_decision_is_limited_without_exposing_credentials(browser, settings):
    from application.tests.test_recovery_postgresql import make_source
    from modules.identity.contracts.recovery import PROCEDURE

    target, reviewer, root, protocol, record = make_source()
    settings.RECOVERY_PROCEDURE = PROCEDURE
    settings.RECOVERY_TRUSTED_ROOT_IDS = [str(root.pk)]
    settings.IDENTITY_LIMITS_OVERRIDES = '{"recovery_decision":[100,60,1,60]}'
    browser.force_login(reviewer)
    url = f"/api/v1/administration/recovery-requests/{record.pk}/decision/"
    body = {"decision": "rejected", "reason": "Rechazo sintético para comprobar la admisión."}
    response = post(browser, url, body)
    assert response.status_code == 200, response.content
    assert response.json()["status"] == "rejected"
    assert_limited(post(browser, url, body))
