"""API002 en URLConf de prueba: CSRF real y caso de alta sobre PostgreSQL."""

import json
import logging
from uuid import UUID

import pytest
from django.core.exceptions import ValidationError as DjangoValidationError
from django.middleware.csrf import get_token
from django.test import Client, override_settings
from django.urls import path
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from api.v1.identity import RegistrationView
from api.views import JSONAPIView
from application.identity import registration as service
from modules.audit.models import AuditEvent
from modules.identity.models import Account, EmailChallenge
from modules.notifications.commands import identity as notification_commands
from modules.notifications.models import OutboxMessage

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db]
PASSWORD = "  Sintética#72-Ciencia#Mar  "
ADDRESS = "persona@example.invalid"
URL = "/api/v1/auth/register/"


class RegistrationTestView(RegistrationView):
    permission_classes = [AllowAny]


class CsrfTestView(JSONAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrf_token": get_token(request._request)})


urlpatterns = [
    path("api/v1/auth/register/", RegistrationTestView.as_view()),
    path("api/v1/_tests/csrf/", CsrfTestView.as_view()),
    path("api/v1/_tests/closed-registration/", RegistrationView.as_view()),
]


@pytest.fixture
def browser(settings):
    settings.ROOT_URLCONF = __name__
    return Client(enforce_csrf_checks=True)


def csrf(browser):
    response = browser.get("/api/v1/_tests/csrf/")
    assert response.status_code == 200
    return {"HTTP_X_CSRFTOKEN": response.json()["csrf_token"]}


def submit(browser, body=None, **headers):
    return browser.post(
        URL,
        body if body is not None else {"email": ADDRESS, "password": PASSWORD},
        content_type="application/json",
        **headers,
    )


def assert_empty():
    assert not any(
        model.objects.exists() for model in (Account, EmailChallenge, AuditEvent, OutboxMessage)
    )


def assert_problem(response, code, status):
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"code", "message", "fields", "request_id"}
    assert body["code"] == code
    assert str(UUID(body["request_id"])) == response["X-Request-ID"]
    assert response["Cache-Control"] == "no-store"
    return body


def test_new_and_existing_responses_are_uniform_and_do_not_set_a_session(browser):
    headers = csrf(browser)
    response = submit(browser, **headers)
    assert response.status_code == 202
    assert response.json() == {"message": service.REGISTRATION_MESSAGE}
    first_account = Account.objects.get()
    original_hash = first_account.password
    response_again = submit(browser, {"email": ADDRESS.upper(), "password": PASSWORD}, **headers)
    assert response_again.status_code == 202 and response_again.content == response.content
    assert Account.objects.count() == 1 and EmailChallenge.objects.count() == 1
    assert OutboxMessage.objects.count() == 1 and AuditEvent.objects.count() == 1
    first_account.refresh_from_db()
    assert first_account.password == original_hash
    assert first_account.last_login is None and first_account.check_password(PASSWORD)
    for result in (response, response_again):
        assert "sessionid" not in result.cookies
        assert result["Cache-Control"] == "no-store"
        assert str(UUID(result["X-Request-ID"])) == result["X-Request-ID"]
        assert ADDRESS not in result.content.decode() and PASSWORD not in result.content.decode()
    assert "sessionid" not in browser.cookies


@pytest.mark.parametrize("mode", ["missing", "wrong", "other-origin", "secure-no-referer"])
def test_csrf_failure_never_creates_a_registration(browser, mode):
    headers = csrf(browser)
    if mode == "missing":
        headers = {}
    elif mode == "wrong":
        headers["HTTP_X_CSRFTOKEN"] = "x" * 64
    elif mode == "other-origin":
        headers["HTTP_ORIGIN"] = "https://foreign.example.invalid"
    else:
        headers["secure"] = True
    assert_problem(submit(browser, **headers), "CSRF_FAILED", 403)
    assert_empty()


@pytest.mark.parametrize("field", ["is_staff", "is_superuser", "verified", "account_id", "policy"])
def test_extra_authority_or_policy_input_is_rejected_before_the_case(browser, field):
    body = assert_problem(
        submit(browser, {"email": ADDRESS, "password": PASSWORD, field: True}, **csrf(browser)),
        "VALIDATION_ERROR",
        400,
    )
    assert any(
        item["path"] == field and item["code"] == "unexpected_field" for item in body["fields"]
    )
    assert_empty()


@pytest.mark.parametrize(
    "password", [None, 123456789, True, [], {}, "", " " * 8, "corta", "a" * 129]
)
def test_invalid_password_is_a_public_field_error_without_partial_registration(browser, password):
    body = assert_problem(
        submit(browser, {"email": ADDRESS, "password": password}, **csrf(browser)),
        "VALIDATION_ERROR",
        400,
    )
    assert any(item["path"] == "password" for item in body["fields"])
    assert_empty()


def test_unsupported_media_query_and_duplicate_json_fields_are_rejected(browser):
    headers = csrf(browser)
    assert_problem(
        browser.post(URL, "email=persona", content_type="text/plain", **headers),
        "UNSUPPORTED_MEDIA_TYPE",
        415,
    )
    assert_problem(
        browser.post(
            URL + "?verified=true",
            {"email": ADDRESS, "password": PASSWORD},
            content_type="application/json",
            **headers,
        ),
        "VALIDATION_ERROR",
        400,
    )
    duplicated = '{"email":"persona@example.invalid","password":"one","password":"two"}'
    assert_problem(
        browser.post(URL, duplicated, content_type="application/json", **headers),
        "VALIDATION_ERROR",
        400,
    )
    assert_problem(browser.get(URL), "METHOD_NOT_ALLOWED", 405)
    assert_empty()


class EchoingPasswordValidator:
    def validate(self, password, user=None):
        raise DjangoValidationError(
            "private-value=%(password)s", code="unknown_private", params={"password": password}
        )

    def get_help_text(self):
        return "Validador sintético no operativo."


def test_unknown_password_validator_cannot_echo_credentials_into_the_public_error(browser):
    with override_settings(
        AUTH_PASSWORD_VALIDATORS=[{"NAME": __name__ + ".EchoingPasswordValidator"}]
    ):
        response = submit(browser, **csrf(browser))
    body = assert_problem(response, "VALIDATION_ERROR", 400)
    assert body["fields"] == [
        {
            "path": "password",
            "code": "password_policy",
            "message": "La contraseña no cumple la política actual.",
        }
    ]
    assert (
        PASSWORD not in response.content.decode()
        and "private-value" not in response.content.decode()
    )
    assert_empty()


@pytest.mark.parametrize("debug", [False, True])
def test_write_failure_is_sanitized_logged_by_type_and_rolls_back(
    browser, monkeypatch, caplog, settings, debug
):
    settings.DEBUG = debug
    original = notification_commands.enqueue_initial_confirmation

    def fail(**kwargs):
        original(**kwargs)
        raise RuntimeError("private-payload " + PASSWORD + " " + ADDRESS)

    monkeypatch.setattr(notification_commands, "enqueue_initial_confirmation", fail)
    with caplog.at_level(logging.ERROR, logger="entrepares.api"):
        response = submit(browser, **csrf(browser))
    assert_problem(response, "INTERNAL_ERROR", 500)
    assert_empty()
    assert PASSWORD not in response.content.decode() and ADDRESS not in response.content.decode()
    messages = " ".join(
        record.getMessage() for record in caplog.records if record.name == "entrepares.api"
    )
    assert "exception_type=RuntimeError" in messages
    assert (
        PASSWORD not in messages and ADDRESS not in messages and "private-payload" not in messages
    )


def test_adapter_remains_closed_by_default_with_valid_csrf(browser):
    result = browser.post(
        "/api/v1/_tests/closed-registration/",
        {"email": ADDRESS, "password": PASSWORD},
        content_type="application/json",
        **csrf(browser),
    )
    assert_problem(result, "AUTH_REQUIRED", 403)
    assert_empty()


def test_production_urlconf_does_not_publish_registration_before_its_guards(browser, settings):
    settings.ROOT_URLCONF = "config.urls"
    assert_problem(
        browser.post(
            URL,
            json.dumps({"email": ADDRESS, "password": PASSWORD}),
            content_type="application/json",
        ),
        "NOT_FOUND",
        404,
    )
    assert_empty()
