"""Fronteras de entrada/origen/configuración sin base de datos."""

from dataclasses import asdict
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.test import RequestFactory

from api.errors import ApiProblem
from api.v1.sessions import LoginInput, SameOriginBootstrap, mutation_gateway
from application.identity.sessions import OwnAccount
from config.session_gateway import DjangoSessionGateway
from config.session_transactions import is_session_mutation


@pytest.mark.parametrize(
    "origin,fetch_site,allowed",
    [
        (None, None, True),
        ("http://testserver", "same-origin", True),
        (None, "none", True),
        ("null", None, False),
        ("https://foreign.example.invalid", None, False),
        ("https://testserver", None, False),
        ("http://testserver", "cross-site", False),
        (None, "same-site", False),
        (None, "cross-site", False),
        ("http://testserver/path", None, False),
    ],
)
def test_csrf_bootstrap_accepts_only_browser_same_origin_or_direct_navigation(
    origin, fetch_site, allowed
):
    headers = {}
    if origin is not None:
        headers["Origin"] = origin
    if fetch_site is not None:
        headers["Sec-Fetch-Site"] = fetch_site
    request = SimpleNamespace(
        headers=headers, _request=SimpleNamespace(scheme="http", get_host=lambda: "testserver")
    )
    assert SameOriginBootstrap().has_permission(request, None) is allowed


def test_login_keeps_password_exact_and_does_not_apply_new_password_policy():
    serializer = LoginInput(data={"email": " Persona@Example.invalid ", "password": "  débil  "})
    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data == {
        "email": "Persona@Example.invalid",
        "password": "  débil  ",
    }
    assert serializer.data == {"email": "Persona@Example.invalid"}


@pytest.mark.parametrize("password", [None, False, 12345, [], {}, "", "  ", "a" * 129])
def test_login_rejects_non_string_empty_or_unbounded_secret(password):
    serializer = LoginInput(data={"email": "persona@example.invalid", "password": password})
    assert not serializer.is_valid() and "password" in serializer.errors


def test_own_account_projection_has_only_identity_and_separate_confirmation_backing():
    result = OwnAccount(uuid4(), "private@example.invalid", False, True)
    assert set(asdict(result)) == {"account_id", "email", "email_confirmed", "personal_verified"}
    assert result.personal_verified and not result.email_confirmed
    assert result.email not in repr(result)


def test_native_mutation_bridge_requires_the_infrastructure_boundary():
    request = SimpleNamespace(entrepares_session_transaction=False)
    with pytest.raises(ApiProblem) as error:
        mutation_gateway(SimpleNamespace(_request=request))
    assert error.value.problem_code == "POLICY_NOT_CONFIGURED"
    gateway = DjangoSessionGateway(request)
    with pytest.raises(RuntimeError, match="transaccional"):
        gateway.establish(account_id=uuid4())
    with pytest.raises(RuntimeError, match="transaccional"):
        gateway.end()


def test_only_post_to_an_implemented_session_mutator_gets_the_outer_transaction(settings):
    settings.ROOT_URLCONF = "config.urls"
    factory = RequestFactory()
    assert is_session_mutation(factory.post("/api/v1/auth/logout/"))
    assert is_session_mutation(factory.post("/api/v1/auth/login/"))
    for request in [
        factory.get("/api/v1/auth/logout/"),
        factory.get("/api/v1/auth/login/"),
        factory.get("/api/v1/auth/csrf/"),
        factory.get("/api/v1/me/"),
        factory.post("/api/v1/not-implemented/"),
    ]:
        assert not is_session_mutation(request)
