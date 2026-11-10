"""Firma/configuración reales, sin BD ni criptografía alternativa."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from django.core import signing

from api.v1.confirmation import TokenInput
from config.email_confirmation import (
    confirmation_origin,
    confirmation_signer,
    domain_procedure_reference,
)
from modules.identity.contracts.confirmation import (
    ConfirmationData,
    ConfirmationUnavailable,
    InvalidConfirmation,
)
from modules.identity.signing import ConfirmationSigner, ConfirmationSigningKey

NOW = datetime(2026, 11, 10, 12, tzinfo=UTC)
SECRET = "synthetic-confirmation-key-only-" + "x" * 40


def signer(version="v1", secret=SECRET):
    return ConfirmationSigner(
        keys=(ConfirmationSigningKey(version, secret),), active_version=version
    )


def data():
    return ConfirmationData(
        uuid4(),
        uuid4(),
        "email_confirmation",
        "v1",
        NOW,
        NOW + timedelta(days=1),
        None,
        None,
        "persona@example.invalid",
    )


def test_signing_binds_exact_address_identity_purpose_expiry_and_hides_private_repr():
    original = data()
    token = signer().issue(original)
    claims = signer().verify(token)
    assert claims.challenge_id == original.challenge_id and claims.account_id == original.account_id
    assert (
        claims.email_snapshot == original.email_snapshot
        and claims.expires_at == original.expires_at.isoformat()
    )
    assert original.email_snapshot not in repr(original) + repr(claims) + repr(signer())
    assert SECRET not in repr(ConfirmationSigningKey("v1", SECRET))


@pytest.mark.parametrize(
    "token", [None, True, 1, {}, "", "x" * 4097, "v1:broken", "v2:broken", "v1:"]
)
def test_malformed_or_unknown_version_is_one_private_conflict(token):
    with pytest.raises(InvalidConfirmation, match="no admite"):
        signer().verify(token)


def test_alteration_wrong_key_and_unconfigured_django_fallback_are_rejected(settings):
    token = signer().issue(data())
    settings.SECRET_KEY_FALLBACKS = [SECRET]
    for forged in (token[:-1] + ("A" if token[-1] != "A" else "B"), "v2:" + token.split(":", 1)[1]):
        with pytest.raises(InvalidConfirmation):
            signer().verify(forged)
    with pytest.raises(InvalidConfirmation):
        signer(secret="different-key-" + "y" * 40).verify(token)


@pytest.mark.parametrize(
    "change",
    [
        {"purpose": "password_reset"},
        {"account_id": "not-a-uuid"},
        {"email": 42},
        {"key_version": "v2"},
        {"extra": "authority"},
        {"expires_at": ""},
    ],
)
def test_even_signed_malformed_claims_or_other_purpose_are_rejected(change):
    token = signer().issue(data()).split(":", 1)[1]
    native = signing.Signer(
        key=SECRET, salt="entrepares.identity.email_confirmation.v1", fallback_keys=()
    )
    payload = native.unsign_object(token)
    payload.update(change)
    with pytest.raises(InvalidConfirmation):
        signer().verify("v1:" + native.sign_object(payload))


def test_explicit_key_rotation_keeps_only_registered_versions():
    old = signer().issue(data())
    ring = ConfirmationSigner(
        keys=(ConfirmationSigningKey("v1", SECRET), ConfirmationSigningKey("v2", "y" * 40)),
        active_version="v2",
    )
    assert ring.verify(old).key_version == "v1"
    assert ring.verify(ring.issue(replace(data(), key_version="v2"))).key_version == "v2"
    with pytest.raises(InvalidConfirmation):
        signer("v2", "y" * 40).verify(old)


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
def test_invalid_key_configuration_never_discloses_secrets(keys, active):
    with pytest.raises(ConfirmationUnavailable) as error:
        ConfirmationSigner(keys=keys, active_version=active)
    assert SECRET not in str(error.value)


@pytest.mark.parametrize(
    "origin",
    [
        "",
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
def test_bad_origin_configuration_is_closed(origin, settings):
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = origin
    with pytest.raises(ConfirmationUnavailable):
        confirmation_origin()


def test_origin_and_procedure_are_server_configuration(settings):
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = "https://entrepares.example.invalid/"
    assert confirmation_origin() == "https://entrepares.example.invalid"
    settings.EMAIL_CONFIRMATION_SIGNING_KEYS = {"v1": SECRET}
    assert confirmation_signer().versions == frozenset({"v1"})
    settings.EMAIL_CONFIRMATION_DOMAIN_PROCEDURE = ""
    assert domain_procedure_reference() is None
    settings.EMAIL_CONFIRMATION_DOMAIN_PROCEDURE = "synthetic-procedure-v1"
    assert domain_procedure_reference() == "synthetic-procedure-v1"
    settings.DEBUG = True
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = "http://localhost:8000"
    assert confirmation_origin() == "http://localhost:8000"
    settings.DEBUG = False
    with pytest.raises(ConfirmationUnavailable):
        confirmation_origin()


@pytest.mark.parametrize("token", [None, True, 123, {}, [], "", "  ", "x" * 4097])
def test_token_input_rejects_wrong_type_blank_and_oversize(token):
    assert not TokenInput(data={"token": token}).is_valid()
