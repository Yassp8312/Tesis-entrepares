"""API011 publicada: sesión nativa, contrato cerrado, no-store y ninguna concesión por JSON."""

from uuid import uuid4

import pytest
from django.test import Client

from api.v1 import access_state as adapter
from application.tests.test_access_state_postgresql import grant, organization, verification
from application.tests.test_password_reset import NOW, PASSWORD
from core.clock import FixedClock
from modules.access.models import Grant
from modules.audit.models import AuditEvent
from modules.identity.models import Account
from modules.organizations.models import Representation

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]
URL = "/api/v1/me/access/"


@pytest.fixture
def source(settings, monkeypatch):
    settings.ACCESS_TRUSTED_ROOT_IDS = []
    settings.ACCESS_POLICY_REFERENCES = "{}"
    settings.ACCESS_ALLOWED_AUDIT_TYPES = []
    settings.RECOVERY_TRUSTED_ROOT_IDS = []
    settings.RECOVERY_PROCEDURE = ""
    monkeypatch.setattr("api.context.SystemClock", lambda: FixedClock(NOW))
    account = Account.objects.create_user("access-http@example.invalid", PASSWORD)
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(account)
    return account, browser


def problem(response, code, status):
    assert response.status_code == status, response.content
    assert response.json()["code"] == code
    assert set(response.json()) == {"code", "message", "fields", "request_id"}
    assert response["X-Request-ID"] == response.json()["request_id"]
    assert response["Cache-Control"] == "no-store"


def test_live_authenticated_route_returns_only_contract_keys_without_csrf_or_mutation(source):
    account, browser = source
    key = browser.session.session_key
    before = list(Account.objects.values())
    response = browser.get(URL)
    assert response.status_code == 200
    assert set(response.json()) == {
        "personal_verified",
        "personal_capabilities",
        "organization_contexts",
        "restriction_summary",
    }
    assert response["Cache-Control"] == "no-store" and response["X-Request-ID"]
    assert not response.json()["personal_verified"]
    assert "profiles.self.manage" in response.json()["personal_capabilities"]
    assert (
        account.email not in response.content.decode() and PASSWORD not in response.content.decode()
    )
    assert "sessionid" not in response.cookies and browser.session.session_key == key
    assert list(Account.objects.values()) == before and not AuditEvent.objects.exists()
    assert not Grant.objects.exists()


@pytest.mark.parametrize("mode", ["anonymous", "inactive", "changed-password"])
def test_session_is_revalidated_natively(source, mode):
    account, browser = source
    if mode == "anonymous":
        browser = Client()
    if mode == "inactive":
        Account.objects.filter(pk=account.pk).update(is_active=False)
    if mode == "changed-password":
        account.set_password("Changed#Synthetic-Access71")
        account.save(update_fields=("password",))
    problem(browser.get(URL), "AUTH_REQUIRED", 403)


@pytest.mark.parametrize(
    "field",
    [
        "account_id",
        "organization_id",
        "capabilities",
        "is_superuser",
        "trusted_root_ids",
        "context",
    ],
)
def test_query_cannot_choose_another_actor_context_or_permissions(source, field):
    account, browser = source
    before = list(Account.objects.values())
    problem(browser.get(URL, {field: str(uuid4())}), "VALIDATION_ERROR", 400)
    assert list(Account.objects.values()) == before and not Grant.objects.exists()


def test_get_body_and_post_cannot_assign_rights(source):
    account, browser = source
    problem(
        browser.generic("GET", URL, '{"is_superuser":true}', content_type="application/json"),
        "VALIDATION_ERROR",
        400,
    )
    headers = {"HTTP_X_CSRFTOKEN": browser.get("/api/v1/auth/csrf/").json()["csrf_token"]}
    problem(
        browser.post(URL, {}, content_type="application/json", **headers), "METHOD_NOT_ALLOWED", 405
    )
    assert not Grant.objects.exists() and not AuditEvent.objects.exists()


def test_organizational_context_has_only_own_current_representation_and_no_personal_upgrade(source):
    account, browser = source
    entity, backing, representation = organization(account)
    response = browser.get(URL)
    data = response.json()
    assert not data["personal_verified"] and "directory.read" not in data["personal_capabilities"]
    assert len(data["organization_contexts"]) == 1
    context = data["organization_contexts"][0]
    assert set(context) == {"organization_id", "name", "representation_id", "capabilities"}
    assert context["organization_id"] == str(entity.pk) and context["representation_id"] == str(
        representation.pk
    )
    assert "directory.read" in context["capabilities"]
    assert "synthetic-only" not in response.content.decode()
    Representation.objects.filter(pk=representation.pk).update(
        revoked_at=NOW, revoked_by=account, revocation_reason="PRIVATE-REASON-SYNTHETIC"
    )
    data = browser.get(URL).json()
    assert not data["organization_contexts"] and "PRIVATE-REASON-SYNTHETIC" not in str(data)


def test_no_stale_capabilities_are_stored_in_session_or_accepted_from_it(source, settings):
    account, browser = source
    row = grant(account, "organizations.verification.review")
    settings.ACCESS_TRUSTED_ROOT_IDS = [str(row.pk)]
    assert "organizations.verification.review" in browser.get(URL).json()["personal_capabilities"]
    session = browser.session
    session["capabilities"] = ["organizations.verification.review"]
    session["is_superuser"] = True
    session.save()
    Grant.objects.filter(pk=row.pk).update(
        ended_at=NOW, ended_by=account, end_reason="Retirada sintética"
    )
    assert (
        "organizations.verification.review" not in browser.get(URL).json()["personal_capabilities"]
    )
    assert browser.get("/api/v1/me/").status_code == 200


def test_invalid_policy_configuration_is_a_sanitized_error(source, settings):
    settings.ACCESS_TRUSTED_ROOT_IDS = ["PRIVATE-invalid-root"]
    response = source[1].get(URL)
    problem(response, "POLICY_NOT_CONFIGURED", 503)
    assert "PRIVATE-invalid-root" not in response.content.decode()


def test_private_internal_error_is_not_echoed_to_json_or_logs(
    source, settings, monkeypatch, caplog
):
    settings.DEBUG = True
    secret = "PRIVATE-SYNTHETIC-ACCESS-EVIDENCE"

    def fail(**kwargs):
        raise RuntimeError(secret)

    monkeypatch.setattr(adapter, "current_access_state", fail)
    response = source[1].get(URL)
    problem(response, "INTERNAL_ERROR", 500)
    assert secret not in response.content.decode() + caplog.text


def test_personal_verification_is_reloaded_in_its_own_field(source):
    account, browser = source
    record = verification(account)
    data = browser.get(URL).json()
    assert data["personal_verified"] and "directory.read" in data["personal_capabilities"]
    from modules.academics.models import PersonalVerification

    PersonalVerification.objects.filter(pk=record.pk).update(status="withdrawn")
    data = browser.get(URL).json()
    assert not data["personal_verified"] and "directory.read" not in data["personal_capabilities"]
