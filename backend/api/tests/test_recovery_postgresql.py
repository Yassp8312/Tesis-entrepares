"""HTTP: expediente restringido, CSRF también anónimo y decisiones sin secretos."""

from uuid import uuid4

import pytest
from django.test import Client
from django.urls import include, path
from rest_framework.permissions import AllowAny

from api.v1.recovery import (
    RecoveryDecisionView,
    RecoveryDetailView,
    RecoveryQueueView,
    RecoveryRequestView,
)
from application.tests.test_password_reset import NOW, SECRET
from application.tests.test_recovery import INPUT, REASON
from application.tests.test_recovery_postgresql import make_source, snapshot
from core.clock import FixedClock
from modules.identity.contracts.recovery import PROCEDURE
from modules.identity.models import RecoveryRequest
from modules.notifications.models import OutboxMessage

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]
INTAKE = "/api/v1/auth/recovery-requests/"
QUEUE = "/api/v1/administration/recovery-requests/"


class OpenIntake(RecoveryRequestView):
    permission_classes = [AllowAny]


class OpenQueue(RecoveryQueueView):
    permission_classes = [AllowAny]


class OpenDetail(RecoveryDetailView):
    permission_classes = [AllowAny]


class OpenDecision(RecoveryDecisionView):
    permission_classes = [AllowAny]


urlpatterns = [
    path("api/v1/auth/recovery-requests/", OpenIntake.as_view()),
    path("api/v1/administration/recovery-requests/", OpenQueue.as_view()),
    path("api/v1/administration/recovery-requests/<uuid:request_id>/", OpenDetail.as_view()),
    path(
        "api/v1/administration/recovery-requests/<uuid:request_id>/decision/",
        OpenDecision.as_view(),
    ),
    path("api/v1/_closed/recovery/", RecoveryRequestView.as_view()),
    path("api/v1/_closed/recovery-review/", RecoveryQueueView.as_view()),
    path("api/v1/", include("api.v1.urls")),
]


@pytest.fixture
def source():
    return make_source()


@pytest.fixture
def browser(settings, monkeypatch, source):
    settings.ROOT_URLCONF = __name__
    settings.RECOVERY_PROCEDURE = PROCEDURE
    settings.RECOVERY_TRUSTED_ROOT_IDS = [str(source[2].pk)]
    settings.PASSWORD_RESET_SIGNING_KEYS = {"v1": SECRET}
    settings.PASSWORD_RESET_ACTIVE_KEY_VERSION = "v1"
    settings.PASSWORD_RESET_PUBLIC_ORIGIN = "https://entrepares.example.invalid"
    monkeypatch.setattr("api.context.SystemClock", lambda: FixedClock(NOW))
    return Client(enforce_csrf_checks=True)


def csrf(browser):
    return {"HTTP_X_CSRFTOKEN": browser.get("/api/v1/auth/csrf/").json()["csrf_token"]}


def post(browser, url, body, **headers):
    return browser.post(url, body, content_type="application/json", **headers)


def decision_url(source):
    return f"{QUEUE}{source[4].pk}/decision/"


def problem(response, code, status):
    assert response.status_code == status, response.content
    assert response.json()["code"] == code
    assert set(response.json()) == {"code", "message", "fields", "request_id"}
    assert response["Cache-Control"] == "no-store"
    assert response["X-Request-ID"] == response.json()["request_id"]


def test_intake_receipt_is_uniform_without_session_id_or_resolved_identity(browser, source):
    headers = csrf(browser)
    results = []
    for email in (source[0].email, "unknown@example.invalid"):
        response = post(browser, INTAKE, {**INPUT, "claimed_email": email}, **headers)
        assert response.status_code == 202 and set(response.json()) == {"message"}
        assert "sessionid" not in response.cookies
        results.append(response.json())
    assert results[0] == results[1]
    assert not RecoveryRequest.objects.exclude(account_id=None).exists()
    assert not OutboxMessage.objects.exists()


@pytest.mark.parametrize("actor", ["anonymous", "ordinary", "reviewer"])
def test_queue_requires_specific_session_authority(browser, source, actor):
    if actor != "anonymous":
        browser.force_login(source[0] if actor == "ordinary" else source[1])
    response = browser.get(QUEUE)
    if actor != "reviewer":
        problem(response, "AUTH_REQUIRED" if actor == "anonymous" else "FORBIDDEN", 403)
    else:
        assert response.status_code == 200 and response.json()["count"] == 1
        row = response.json()["results"][0]
        assert row["account_id"] is None and row["reply_contact"] == INPUT["reply_contact"]


def test_reviewer_decision_returns_only_private_contract_not_token_or_session(browser, source):
    browser.force_login(source[1])
    key = browser.session.session_key
    response = post(
        browser, decision_url(source), {"decision": "approved", "reason": REASON}, **csrf(browser)
    )
    assert response.status_code == 200, response.content
    row = response.json()
    assert row["status"] == "approved" and row["account_id"] == str(source[0].pk)
    assert set(row) == {
        "id",
        "claimed_email",
        "account_id",
        "reply_contact",
        "statement",
        "status",
        "decided_by",
        "decided_at",
        "decision_reason",
        "created_at",
    }
    assert "token" not in response.content.decode() and "password" not in response.content.decode()
    assert "sessionid" not in response.cookies and browser.session.session_key == key
    assert browser.get("/api/v1/me/").json()["id"] == str(source[1].pk)
    problem(
        post(
            browser,
            decision_url(source),
            {"decision": "approved", "reason": REASON},
            **csrf(browser),
        ),
        "STATE_CONFLICT",
        409,
    )


@pytest.mark.parametrize("mode", ["missing", "wrong", "origin", "secure-no-referer"])
@pytest.mark.parametrize("which", ["intake", "decision"])
def test_csrf_prevents_any_write_for_both_mutations(browser, source, mode, which):
    browser.force_login(source[1])
    headers = csrf(browser)
    if mode == "missing":
        headers = {}
    if mode == "wrong":
        headers["HTTP_X_CSRFTOKEN"] = "x" * 64
    if mode == "origin":
        headers["HTTP_ORIGIN"] = "https://foreign.example.invalid"
    if mode == "secure-no-referer":
        headers["secure"] = True
    before = snapshot()
    response = post(
        browser,
        INTAKE if which == "intake" else decision_url(source),
        INPUT if which == "intake" else {"decision": "approved", "reason": REASON},
        **headers,
    )
    problem(response, "CSRF_FAILED", 403)
    assert snapshot() == before


@pytest.mark.parametrize(
    "extra", ["account_id", "reply_contact", "identity_verified", "trusted_root_ids"]
)
def test_decision_does_not_accept_identity_or_destination_from_request(browser, source, extra):
    browser.force_login(source[1])
    before = snapshot()
    response = post(
        browser,
        decision_url(source),
        {"decision": "approved", "reason": REASON, extra: str(uuid4())},
        **csrf(browser),
    )
    problem(response, "VALIDATION_ERROR", 400)
    assert snapshot() == before


@pytest.mark.parametrize(
    "query", ["?page=0", "?page_size=101", "?page=1&page=2", "?account_id=other", "?page=1.2"]
)
def test_queue_has_closed_bounded_query(browser, source, query):
    browser.force_login(source[1])
    problem(browser.get(QUEUE + query), "VALIDATION_ERROR", 400)


def test_unconfigured_procedure_prevents_review_and_credential_changes(browser, source, settings):
    browser.force_login(source[1])
    settings.RECOVERY_PROCEDURE = ""
    before = snapshot()
    problem(
        post(
            browser,
            decision_url(source),
            {"decision": "approved", "reason": REASON},
            **csrf(browser),
        ),
        "POLICY_NOT_CONFIGURED",
        503,
    )
    assert snapshot() == before


def test_unconfigured_mail_does_not_prevent_rejection(browser, source, settings):
    browser.force_login(source[1])
    settings.PASSWORD_RESET_PUBLIC_ORIGIN = ""
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = ""
    headers = csrf(browser)
    problem(
        post(browser, decision_url(source), {"decision": "approved", "reason": REASON}, **headers),
        "POLICY_NOT_CONFIGURED",
        503,
    )
    response = post(
        browser, decision_url(source), {"decision": "rejected", "reason": REASON}, **headers
    )
    assert response.status_code == 200 and response.json()["status"] == "rejected"
    assert not OutboxMessage.objects.exists()


def test_closed_base_adapters_and_authenticated_published_review(browser, source, settings):
    headers = csrf(browser)
    problem(post(browser, "/api/v1/_closed/recovery/", INPUT, **headers), "FORBIDDEN", 403)
    browser.force_login(source[1])
    problem(browser.get("/api/v1/_closed/recovery-review/"), "FORBIDDEN", 403)
    settings.ROOT_URLCONF = "config.urls"
    for url in (INTAKE, decision_url(source)):
        problem(browser.get(url), "METHOD_NOT_ALLOWED", 405)
    assert browser.get(QUEUE).status_code == 200


def test_unexpected_errors_and_logs_do_not_echo_private_evidence(
    browser, source, monkeypatch, settings, caplog
):
    settings.DEBUG = True
    from api.v1 import recovery

    def fail(**kwargs):
        raise RuntimeError(REASON + INPUT["reply_contact"])

    monkeypatch.setattr(recovery.recovery, "submit_recovery", fail)
    response = post(browser, INTAKE, INPUT, **csrf(browser))
    problem(response, "INTERNAL_ERROR", 500)
    assert REASON not in response.content.decode() + caplog.text
    assert INPUT["reply_contact"] not in response.content.decode() + caplog.text
