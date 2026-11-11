"""HTTP real: acuses privados, CSRF, sesiones invalidadas y errores sin secretos."""

import pytest
from django.test import Client
from django.urls import include, path
from rest_framework.permissions import AllowAny

from api.v1.password_reset import PasswordResetConsumeView, PasswordResetRequestView
from application.identity import password_reset as service
from application.tests.test_password_reset import NEW_PASSWORD, NOW, PASSWORD, SECRET
from application.tests.test_password_reset_postgresql import make_source, snapshot, token_for
from core.clock import FixedClock
from modules.academics.models import PersonalVerification
from modules.identity.models import Account
from modules.notifications.models import OutboxMessage

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]
REQUEST = "/api/v1/auth/password-resets/"
CONSUME = REQUEST + "consume/"


class OpenRequest(PasswordResetRequestView):
    permission_classes = [AllowAny]


class OpenConsume(PasswordResetConsumeView):
    permission_classes = [AllowAny]


urlpatterns = [
    path("api/v1/auth/password-resets/", OpenRequest.as_view()),
    path("api/v1/auth/password-resets/consume/", OpenConsume.as_view()),
    path("api/v1/_closed/reset/", PasswordResetRequestView.as_view()),
    path("api/v1/_closed/reset-consume/", PasswordResetConsumeView.as_view()),
    path("api/v1/", include("api.v1.urls")),
]


@pytest.fixture
def source():
    return make_source()


@pytest.fixture
def browser(settings, monkeypatch):
    settings.ROOT_URLCONF = __name__
    settings.PASSWORD_RESET_SIGNING_KEYS = {"v1": SECRET}
    settings.PASSWORD_RESET_ACTIVE_KEY_VERSION = "v1"
    settings.PASSWORD_RESET_PUBLIC_ORIGIN = "https://entrepares.example.invalid"
    monkeypatch.setattr("api.context.SystemClock", lambda: FixedClock(NOW))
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


def test_request_uniform_for_existing_and_unknown_accounts_does_not_reveal_ids(browser, source):
    headers = csrf(browser)
    for address in (source[0].email, "unknown@example.invalid"):
        response = post(browser, REQUEST, {"email": address}, **headers)
        assert response.status_code == 202 and response.json() == {
            "message": service.PASSWORD_RESET_MESSAGE
        }
        assert "sessionid" not in response.cookies
        assert (
            address not in response.content.decode()
            and str(source[0].pk) not in response.content.decode()
        )
    assert OutboxMessage.objects.count() == 1


def test_consume_is_anonymous_does_not_login_and_replay_is_conflict(browser, source):
    headers = csrf(browser)
    response = post(browser, CONSUME, {"token": source[2], "new_password": NEW_PASSWORD}, **headers)
    assert response.status_code == 204 and response.content == b""
    assert "sessionid" not in response.cookies and "sessionid" not in browser.cookies
    assert response["Cache-Control"] == "no-store"
    before = snapshot()
    problem(
        post(browser, CONSUME, {"token": source[2], "new_password": NEW_PASSWORD}, **headers),
        "STATE_CONFLICT",
        409,
    )
    assert snapshot() == before


def test_old_sessions_fail_native_hash_check_while_other_accounts_keep_access(browser, source):
    first = Client(enforce_csrf_checks=True)
    second = Client(enforce_csrf_checks=True)
    first.force_login(source[0])
    second.force_login(source[0])
    # Simula preparar el correo después de iniciar esas sesiones. Django liga
    # el comprobante a last_login y rechaza correctamente un enlace anterior.
    reset_token = token_for(source[1])
    other = Account.objects.create_user("other-session@example.invalid", PASSWORD)
    browser.force_login(other)
    key = browser.session.session_key
    response = post(
        browser, CONSUME, {"token": reset_token, "new_password": NEW_PASSWORD}, **csrf(browser)
    )
    assert response.status_code == 204 and browser.session.session_key == key
    assert browser.get("/api/v1/me/").status_code == 200
    for stale in (first, second):
        problem(stale.get("/api/v1/me/"), "AUTH_REQUIRED", 403)
        assert "_auth_user_id" not in stale.session
    source[0].refresh_from_db()
    assert source[0].check_password(NEW_PASSWORD) and not source[0].check_password(PASSWORD)
    assert not PersonalVerification.objects.exists()


def test_reset_from_own_session_does_not_refresh_authentication(browser, source):
    browser.force_login(source[0])
    token = token_for(source[1])
    response = post(
        browser, CONSUME, {"token": token, "new_password": NEW_PASSWORD}, **csrf(browser)
    )
    assert response.status_code == 204 and "sessionid" not in response.cookies
    problem(browser.get("/api/v1/me/"), "AUTH_REQUIRED", 403)
    assert "_auth_user_id" not in browser.session


@pytest.mark.parametrize("url", [REQUEST, CONSUME])
@pytest.mark.parametrize("mode", ["missing", "wrong", "foreign-origin", "secure-no-referer"])
def test_csrf_rejections_cannot_change_credentials_or_challenges(browser, source, url, mode):
    headers = csrf(browser)
    if mode == "missing":
        headers = {}
    elif mode == "wrong":
        headers["HTTP_X_CSRFTOKEN"] = "x" * 64
    elif mode == "foreign-origin":
        headers["HTTP_ORIGIN"] = "https://foreign.example.invalid"
    else:
        headers["secure"] = True
    before = snapshot()
    body = (
        {"email": source[0].email}
        if url == REQUEST
        else {"token": source[2], "new_password": NEW_PASSWORD}
    )
    problem(post(browser, url, body, **headers), "CSRF_FAILED", 403)
    assert snapshot() == before


def test_routes_stay_closed_and_production_does_not_publish_them_before_limits(
    browser, source, settings
):
    headers = csrf(browser)
    problem(
        post(browser, "/api/v1/_closed/reset/", {"email": source[0].email}, **headers),
        "FORBIDDEN",
        403,
    )
    problem(
        post(
            browser,
            "/api/v1/_closed/reset-consume/",
            {"token": source[2], "new_password": NEW_PASSWORD},
            **headers,
        ),
        "FORBIDDEN",
        403,
    )
    settings.ROOT_URLCONF = "config.urls"
    for url, body in [
        (REQUEST, {"email": source[0].email}),
        (CONSUME, {"token": source[2], "new_password": NEW_PASSWORD}),
    ]:
        problem(post(browser, url, body, **headers), "NOT_FOUND", 404)


@pytest.mark.parametrize(
    "body",
    [
        {"token": 42, "new_password": NEW_PASSWORD},
        {"token": "x", "new_password": True},
        {"token": "x", "new_password": NEW_PASSWORD, "account_id": "other"},
        {"token": "x", "new_password": " " * 20},
        {"token": "x", "new_password": "x" * 129},
    ],
)
def test_invalid_or_authority_bearing_bodies_never_change_state(browser, source, body):
    before = snapshot()
    problem(post(browser, CONSUME, body, **csrf(browser)), "VALIDATION_ERROR", 400)
    assert snapshot() == before


def test_password_policy_errors_are_sanitized_and_do_not_consume_token(browser, source):
    before = snapshot()
    response = post(
        browser, CONSUME, {"token": source[2], "new_password": "short"}, **csrf(browser)
    )
    problem(response, "VALIDATION_ERROR", 400)
    assert {item["path"] for item in response.json()["fields"]} == {"new_password"}
    assert snapshot() == before
    assert (
        source[2] not in response.content.decode()
        and source[0].email not in response.content.decode()
    )


def test_get_query_duplicates_and_wrong_content_type_never_consume(browser, source):
    headers = csrf(browser)
    before = snapshot()
    problem(browser.get(CONSUME), "METHOD_NOT_ALLOWED", 405)
    problem(
        post(
            browser,
            CONSUME + "?token=ignored",
            {"token": source[2], "new_password": NEW_PASSWORD},
            **headers,
        ),
        "VALIDATION_ERROR",
        400,
    )
    problem(
        browser.post(CONSUME, "x", content_type="text/plain", **headers),
        "UNSUPPORTED_MEDIA_TYPE",
        415,
    )
    problem(
        post(browser, CONSUME, '{"token":"a","token":"b","new_password":"x"}', **headers),
        "VALIDATION_ERROR",
        400,
    )
    assert snapshot() == before


def test_bad_configuration_is_closed_before_writes(browser, source, settings):
    headers = csrf(browser)
    before = snapshot()
    settings.PASSWORD_RESET_PUBLIC_ORIGIN = "https://example.invalid?"
    problem(
        post(browser, REQUEST, {"email": source[0].email}, **headers), "POLICY_NOT_CONFIGURED", 503
    )
    settings.PASSWORD_RESET_SIGNING_KEYS = {}
    problem(
        post(browser, CONSUME, {"token": source[2], "new_password": NEW_PASSWORD}, **headers),
        "POLICY_NOT_CONFIGURED",
        503,
    )
    assert snapshot() == before


@pytest.mark.parametrize("debug", [False, True])
def test_audit_failure_after_change_rolls_back_without_leaking_credentials(
    browser, source, settings, monkeypatch, caplog, debug
):
    settings.DEBUG = debug
    original = service.audit_commands.append_event

    def fail(**kwargs):
        original(**kwargs)
        raise RuntimeError(source[2] + source[0].email + SECRET + NEW_PASSWORD)

    monkeypatch.setattr(service.audit_commands, "append_event", fail)
    before = snapshot()
    response = post(
        browser, CONSUME, {"token": source[2], "new_password": NEW_PASSWORD}, **csrf(browser)
    )
    problem(response, "INTERNAL_ERROR", 500)
    assert snapshot() == before
    for private in (source[2], source[0].email, SECRET, NEW_PASSWORD):
        assert private not in response.content.decode() + caplog.text
