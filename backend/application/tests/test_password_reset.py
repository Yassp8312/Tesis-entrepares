"""Firma nativa, separación de finalidad, configuración y límites de entradas."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from django.contrib.auth.hashers import make_password
from django.core import signing

from api.v1.password_reset import PasswordResetConsumeInput
from config.password_reset import password_reset_origin, password_reset_signer
from modules.identity.contracts.confirmation import ConfirmationData, InvalidConfirmation
from modules.identity.contracts.password_reset import (
    InvalidPasswordReset,
    PasswordResetPolicy,
    PasswordResetUnavailable,
    ResetCredentials,
)
from modules.identity.password_reset_signing import PasswordResetSigner
from modules.identity.signing import ConfirmationSigner, ConfirmationSigningKey

NOW = datetime(2026, 11, 11, 12, tzinfo=UTC)
SECRET = "synthetic-reset-secret-not-a-live-key-" + "x" * 40
PASSWORD = "  Prueba#71-Ciencia-Mar  "
NEW_PASSWORD = "  Futuro#84-Ciencia-Red  "


def signer(version="v1", secret=SECRET):
    return PasswordResetSigner(
        keys=(ConfirmationSigningKey(version, secret),), active_version=version
    )


def data():
    account = uuid4()
    return (
        ConfirmationData(
            uuid4(),
            account,
            "password_reset",
            "v1",
            NOW,
            NOW + timedelta(minutes=30),
            None,
            None,
            "Persona@Example.invalid",
        ),
        ResetCredentials(account, "Persona@Example.invalid", "synthetic-encoded-hash", None),
    )


def test_native_proof_binds_password_last_login_and_address_without_exposing_them():
    item, credentials = data()
    token = signer().issue(item, credentials)
    claims = signer().verify(token)
    assert signer().matches_credentials(claims, credentials, now=NOW)
    for field, value in [
        ("password", "another-encoded-hash"),
        ("last_login", NOW),
        ("email", "changed@example.invalid"),
        ("account_id", uuid4()),
    ]:
        assert not signer().matches_credentials(
            claims, replace(credentials, **{field: value}), now=NOW
        )
    for private in (credentials.email, credentials.password, SECRET, claims.credential_proof):
        assert private not in repr(credentials) + repr(claims) + repr(signer())


def test_confirmation_and_password_reset_cannot_exchange_tokens_even_with_same_key():
    item, credentials = data()
    reset = signer().issue(item, credentials)
    confirmation = ConfirmationSigner(
        keys=(ConfirmationSigningKey("v1", SECRET),), active_version="v1"
    )
    with pytest.raises(InvalidConfirmation):
        confirmation.verify(reset)
    token = confirmation.issue(replace(item, purpose="email_confirmation"))
    with pytest.raises(InvalidPasswordReset):
        signer().verify(token)


@pytest.mark.parametrize("token", [None, True, 12, {}, [], "", "v1:", "v2:unknown", "x" * 4097])
def test_malformed_tokens_are_private_conflicts(token):
    with pytest.raises(InvalidPasswordReset):
        signer().verify(token)


@pytest.mark.parametrize(
    "change",
    [
        {"purpose": "email_confirmation"},
        {"account_id": "wrong"},
        {"challenge_id": 3},
        {"email": []},
        {"key_version": "v2"},
        {"extra": "admin"},
        {"credential_proof": ""},
        {"expires_at": ""},
    ],
)
def test_signed_malformed_claims_are_rejected(change):
    item, credentials = data()
    native = signing.Signer(
        key=SECRET, salt="entrepares.identity.password_reset.v1", fallback_keys=()
    )
    payload = native.unsign_object(signer().issue(item, credentials).split(":", 1)[1])
    payload.update(change)
    with pytest.raises(InvalidPasswordReset):
        signer().verify("v1:" + native.sign_object(payload))


def test_rotation_is_explicit_and_django_fallback_does_not_authorize_old_versions(settings):
    item, credentials = data()
    token = signer().issue(item, credentials)
    settings.SECRET_KEY_FALLBACKS = [SECRET]
    rotated = PasswordResetSigner(
        keys=(ConfirmationSigningKey("v1", SECRET), ConfirmationSigningKey("v2", "y" * 48)),
        active_version="v2",
    )
    assert rotated.matches_credentials(rotated.verify(token), credentials, now=NOW)
    assert (
        rotated.verify(rotated.issue(replace(item, key_version="v2"), credentials)).key_version
        == "v2"
    )
    for invalid_signer in (signer("v2", "y" * 48), signer(secret="other-key-" + "z" * 40)):
        with pytest.raises(InvalidPasswordReset):
            invalid_signer.verify(token)
    with pytest.raises(InvalidPasswordReset):
        signer().verify(token[:-1] + ("A" if token[-1] != "A" else "B"))


@pytest.mark.parametrize(
    "keys,active",
    [
        ((), "v1"),
        ((ConfirmationSigningKey("v1", "short"),), "v1"),
        ((ConfirmationSigningKey("sample-only", SECRET),), "sample-only"),
        ((ConfirmationSigningKey("v1", SECRET),), "missing"),
        ((ConfirmationSigningKey("v1", SECRET), ConfirmationSigningKey("v1", SECRET)), "v1"),
    ],
)
def test_bad_signing_configuration_is_closed(keys, active):
    with pytest.raises(PasswordResetUnavailable):
        PasswordResetSigner(keys=keys, active_version=active)


@pytest.mark.parametrize("ttl", [True, 0, 59, 3601, 86400, "1800"])
def test_password_reset_policy_has_bounded_server_lifetime(ttl):
    with pytest.raises(ValueError):
        PasswordResetPolicy(ttl_seconds=ttl)


@pytest.mark.parametrize(
    "origin",
    [
        None,
        4,
        "http://example.invalid",
        "https://user:pw@example.invalid",
        "https://example.invalid/path",
        "https://example.invalid?x=1",
        "https://example.invalid#part",
        "https://example.invalid?",
        "https://example.invalid#",
        "https://*.example.invalid",
        "https://example.invalid:0",
        "https://example.invalid\\@evil.invalid",
        "https://example.invalid\n",
        "https://example.invalid:99999",
    ],
)
def test_origin_does_not_accept_request_controlled_or_unprotected_destinations(origin, settings):
    settings.PASSWORD_RESET_PUBLIC_ORIGIN = origin
    with pytest.raises(PasswordResetUnavailable):
        password_reset_origin()


def test_explicit_origin_fallback_and_debug_loopback_only(settings):
    settings.PASSWORD_RESET_PUBLIC_ORIGIN = ""
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = "https://entrepares.example.invalid/"
    assert password_reset_origin() == "https://entrepares.example.invalid"
    settings.PASSWORD_RESET_SIGNING_KEYS = {"v1": SECRET}
    assert password_reset_signer().versions == frozenset({"v1"})
    settings.PASSWORD_RESET_PUBLIC_ORIGIN = "http://127.0.0.1:8000"
    settings.DEBUG = True
    assert password_reset_origin() == "http://127.0.0.1:8000"
    settings.DEBUG = False
    with pytest.raises(PasswordResetUnavailable):
        password_reset_origin()
    settings.PASSWORD_RESET_PUBLIC_ORIGIN = ""
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = ""
    with pytest.raises(PasswordResetUnavailable):
        password_reset_origin()


@pytest.mark.parametrize(
    "body",
    [
        {"token": 1, "new_password": NEW_PASSWORD},
        {"token": "x", "new_password": 1},
        {"token": " ", "new_password": NEW_PASSWORD},
        {"token": "x", "new_password": "  "},
        {"token": "x", "new_password": "x" * 129},
        {"token": "x", "new_password": NEW_PASSWORD, "account_id": str(uuid4())},
        {"token": "x", "new_password": NEW_PASSWORD, "email": "other@example.invalid"},
    ],
)
def test_closed_inputs_reject_coercion_authority_and_blank_passwords(body):
    assert not PasswordResetConsumeInput(data=body).is_valid()


def test_password_input_preserves_spaces_and_proof_does_not_contain_raw_hash():
    body = {"token": "synthetic", "new_password": NEW_PASSWORD}
    serializer = PasswordResetConsumeInput(data=body)
    assert serializer.is_valid() and serializer.validated_data == body
    item, credentials = data()
    credentials = replace(credentials, password=make_password(PASSWORD))
    token = signer().issue(item, credentials)
    payload = signing.Signer(
        key=SECRET, salt="entrepares.identity.password_reset.v1", fallback_keys=()
    ).unsign_object(token.split(":", 1)[1])
    assert PASSWORD not in str(payload) and credentials.password not in str(payload)
