"""Adaptadores cerrados y pruebas HTTP con CSRF nativo; no rutas anticipadas."""

import pytest
from django.test import Client
from django.urls import path
from rest_framework.permissions import AllowAny, IsAuthenticated

from api.v1.confirmation import EmailConfirmationConsumeView, EmailConfirmationRequestView
from api.v1.sessions import CsrfBootstrapView
from application.identity import confirmation as service
from application.tests.test_confirmation import SECRET
from application.tests.test_confirmation_postgresql import NOW, make_source, snapshot
from core.clock import FixedClock
from modules.identity.models import Account, EmailChallenge
from modules.notifications.models import OutboxMessage

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]
REQUEST = "/api/v1/me/email-confirmations/"
CONSUME = "/api/v1/auth/email-confirmations/consume/"


class OpenRequestView(EmailConfirmationRequestView):
    permission_classes = [IsAuthenticated]


class OpenConsumeView(EmailConfirmationConsumeView):
    permission_classes = [AllowAny]


urlpatterns = [
    path("api/v1/auth/csrf/", CsrfBootstrapView.as_view()),
    path("api/v1/me/email-confirmations/", OpenRequestView.as_view()),
    path("api/v1/auth/email-confirmations/consume/", OpenConsumeView.as_view()),
    path("api/v1/_closed/request/", EmailConfirmationRequestView.as_view()),
    path("api/v1/_closed/consume/", EmailConfirmationConsumeView.as_view()),
]


@pytest.fixture
def source():
    return make_source()


@pytest.fixture
def browser(settings):
    settings.ROOT_URLCONF = __name__
    settings.EMAIL_CONFIRMATION_SIGNING_KEYS = {"v1": SECRET}
    settings.EMAIL_CONFIRMATION_ACTIVE_KEY_VERSION = "v1"
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = "https://entrepares.example.invalid"
    settings.EMAIL_CONFIRMATION_DOMAIN_PROCEDURE = ""
    return Client(enforce_csrf_checks=True)


def csrf(browser):
    return {"HTTP_X_CSRFTOKEN": browser.get("/api/v1/auth/csrf/").json()["csrf_token"]}


def post(browser, url, body, **headers):
    return browser.post(url, body, content_type="application/json", **headers)


def problem(response, code, status):
    assert response.status_code == status
    assert response.json()["code"] == code
    assert set(response.json()) == {"code", "message", "fields", "request_id"}
    assert response["X-Request-ID"] == response.json()["request_id"]
    assert response["Cache-Control"] == "no-store"


def test_consume_anonymously_never_logs_in_and_replay_is_private_conflict(
    browser, source, monkeypatch
):
    monkeypatch.setattr(
        "api.context.SystemClock",
        lambda: FixedClock(NOW),
    )
    headers = csrf(browser)
    result = post(browser, CONSUME, {"token": source[2]}, **headers)
    assert result.status_code == 200
    assert result.json() == {
        "email_confirmed": True,
        "personal_verified": False,
        "automatic_verification_applied": False,
    }
    assert "sessionid" not in result.cookies and "sessionid" not in browser.cookies
    assert result["Cache-Control"] == "no-store" and source[0].email not in result.content.decode()
    before = snapshot()
    problem(post(browser, CONSUME, {"token": source[2]}, **headers), "STATE_CONFLICT", 409)
    assert snapshot() == before


def test_another_open_session_is_preserved_and_cannot_redirect_the_confirmation(
    browser, source, monkeypatch
):
    monkeypatch.setattr("api.context.SystemClock", lambda: FixedClock(NOW))
    other = Account.objects.create_user("other-session@example.invalid")
    browser.force_login(other)
    session_key = browser.session.session_key
    result = post(browser, CONSUME, {"token": source[2]}, **csrf(browser))
    assert result.status_code == 200 and result.json()["email_confirmed"]
    assert browser.session.session_key == session_key
    assert browser.session["_auth_user_id"] == str(other.pk)
    assert EmailChallenge.objects.get().account_id == source[0].pk
    assert EmailChallenge.objects.get().consumed_at == NOW
    assert "sessionid" not in result.cookies


def test_request_reads_account_and_recipient_from_authenticated_session_only(
    browser, source, monkeypatch
):

    monkeypatch.setattr("api.context.SystemClock", lambda: FixedClock(NOW))
    browser.force_login(source[0])
    headers = csrf(browser)
    result = post(browser, REQUEST, {}, **headers)
    assert result.status_code == 202 and result.json() == {
        "message": service.CONFIRMATION_REQUEST_MESSAGE
    }
    assert OutboxMessage.objects.get().destination == source[0].email
    assert OutboxMessage.objects.get().recipient_account_id == source[0].pk
    assert "sessionid" not in result.cookies
    before = snapshot()
    problem(
        post(browser, REQUEST, {"email": "other@example.invalid"}, **headers),
        "VALIDATION_ERROR",
        400,
    )
    problem(post(browser, REQUEST + "?account_id=other", {}, **headers), "VALIDATION_ERROR", 400)
    assert snapshot() == before


@pytest.mark.parametrize("url", [REQUEST, CONSUME])
@pytest.mark.parametrize("mode", ["missing", "wrong", "foreign-origin", "secure-no-referer"])
def test_csrf_rejection_is_effect_free_for_both_mutations(browser, source, url, mode):
    browser.force_login(source[0])
    headers = csrf(browser)
    if mode == "missing":
        headers = {}
    elif mode == "wrong":
        headers["HTTP_X_CSRFTOKEN"] = "x" * 64
    elif mode == "foreign-origin":
        headers["HTTP_ORIGIN"] = "https://other.example.invalid"
    else:
        headers["secure"] = True
    before = snapshot()
    problem(
        post(browser, url, {"token": source[2]} if url == CONSUME else {}, **headers),
        "CSRF_FAILED",
        403,
    )
    assert snapshot() == before


def test_request_requires_authentication_and_default_views_remain_closed(browser, source):
    headers = csrf(browser)
    problem(post(browser, REQUEST, {}, **headers), "AUTH_REQUIRED", 403)
    browser.force_login(source[0])
    problem(post(browser, "/api/v1/_closed/request/", {}, **headers), "FORBIDDEN", 403)
    problem(
        post(browser, "/api/v1/_closed/consume/", {"token": source[2]}, **headers),
        "FORBIDDEN",
        403,
    )


def test_production_routes_are_not_published_before_shared_limits(browser, settings, source):
    settings.ROOT_URLCONF = "config.urls"
    headers = csrf(browser)
    problem(post(browser, REQUEST, {}, **headers), "NOT_FOUND", 404)
    problem(post(browser, CONSUME, {"token": source[2]}, **headers), "NOT_FOUND", 404)


@pytest.mark.parametrize(
    "body",
    [
        {"token": 4},
        {"token": " "},
        {"token": "x" * 4097},
        {"token": "abc", "domain": "uci.cu"},
        {"token": "abc", "account_id": "other"},
    ],
)
def test_closed_token_input_never_accepts_authority_or_echoes_content(browser, source, body):
    before = snapshot()
    problem(post(browser, CONSUME, body, **csrf(browser)), "VALIDATION_ERROR", 400)
    assert snapshot() == before


def test_token_is_post_only_json_and_never_consumed_by_get_query_or_bad_json(browser, source):
    headers = csrf(browser)
    before = snapshot()
    problem(browser.get(CONSUME), "METHOD_NOT_ALLOWED", 405)
    problem(
        post(browser, CONSUME + "?token=ignored", {"token": source[2]}, **headers),
        "VALIDATION_ERROR",
        400,
    )
    problem(
        browser.post(CONSUME, "token=ignored", content_type="text/plain", **headers),
        "UNSUPPORTED_MEDIA_TYPE",
        415,
    )
    problem(post(browser, CONSUME, '{"token":"a","token":"b"}', **headers), "VALIDATION_ERROR", 400)
    assert snapshot() == before


def test_missing_origin_or_key_configuration_fails_before_request_writes(browser, settings, source):
    browser.force_login(source[0])
    headers = csrf(browser)
    before = snapshot()
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = ""
    problem(post(browser, REQUEST, {}, **headers), "POLICY_NOT_CONFIGURED", 503)
    settings.EMAIL_CONFIRMATION_SIGNING_KEYS = {}
    problem(post(browser, CONSUME, {"token": source[2]}, **headers), "POLICY_NOT_CONFIGURED", 503)
    assert snapshot() == before


@pytest.mark.parametrize("debug", [False, True])
def test_failure_logs_only_type_and_correlation_and_rolls_back(
    browser, source, settings, monkeypatch, caplog, debug
):

    settings.DEBUG = debug
    monkeypatch.setattr("api.context.SystemClock", lambda: FixedClock(NOW))
    original = service.audit_commands.append_event

    def fail(**kwargs):
        original(**kwargs)
        raise RuntimeError(source[2] + source[0].email + SECRET)

    monkeypatch.setattr(service.audit_commands, "append_event", fail)
    before = snapshot()
    result = post(browser, CONSUME, {"token": source[2]}, **csrf(browser))
    problem(result, "INTERNAL_ERROR", 500)
    assert snapshot() == before
    for private in (source[2], source[0].email, SECRET):
        assert private not in result.content.decode() + caplog.text
