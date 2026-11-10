"""Contrato de entrada cerrado y proyecciones sin credenciales, sin base de datos."""

from dataclasses import FrozenInstanceError, asdict
from uuid import uuid4

import pytest

from api.v1.identity import RegisterInput, RegistrationView
from application.identity.registration import RegistrationReceipt, register_account
from core.clock import FixedClock
from core.correlation import OperationContext
from modules.identity.commands.registration import create_registration_account
from modules.identity.contracts.registration import EmailConfirmationPolicy, NewRegistrationAccount
from modules.notifications.commands.identity import enqueue_initial_confirmation
from modules.notifications.contracts.identity import EmailConfirmationIntent


@pytest.mark.parametrize(
    "extra",
    ["is_staff", "is_superuser", "is_active", "verified", "university", "account_id", "policy"],
)
def test_register_input_rejects_client_authority_and_configuration(extra):
    serializer = RegisterInput(
        data={"email": "persona@example.invalid", "password": "Sintética#72-Ciencia", extra: True}
    )
    assert not serializer.is_valid()
    assert serializer.errors[extra][0].code == "unexpected_field"


@pytest.mark.parametrize("password", [None, 123456789, 1.5, True, [], {}, "", "a" * 129])
def test_password_input_requires_a_bounded_string(password):
    serializer = RegisterInput(data={"email": "persona@example.invalid", "password": password})
    assert not serializer.is_valid() and "password" in serializer.errors


def test_password_preserves_spaces_and_is_never_serialized_as_output():
    serializer = RegisterInput(
        data={"email": " Persona@Example.invalid ", "password": "  Sintética#72-Ciencia  "}
    )
    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data == {
        "email": "Persona@Example.invalid",
        "password": "  Sintética#72-Ciencia  ",
    }
    assert serializer.data == {"email": "Persona@Example.invalid"}


@pytest.mark.parametrize(
    "changes",
    [
        {"ttl_seconds": True},
        {"ttl_seconds": 0},
        {"ttl_seconds": 59},
        {"ttl_seconds": 604801},
        {"key_version": ""},
        {"key_version": "sample-only"},
        {"key_version": "a" * 33},
        {"key_version": "v1\n"},
    ],
)
def test_confirmation_policy_is_internal_bounded_and_distinct_from_samples(changes):
    with pytest.raises(ValueError):
        EmailConfirmationPolicy(**changes)


def test_receipt_and_internal_representations_do_not_reveal_account_or_contact():
    receipt = RegistrationReceipt()
    assert set(asdict(receipt)) == {"message"}
    assert "Si el registro procede" in receipt.message
    with pytest.raises(FrozenInstanceError):
        receipt.message = "cambiado"
    identifier = uuid4()
    address = "private-synthetic@example.invalid"
    assert address not in repr(NewRegistrationAccount(identifier, address))
    assert address not in repr(EmailConfirmationIntent(uuid4(), identifier, address))
    # El adaptador sigue cerrado incluso si se incluye accidentalmente su clase.
    assert not RegistrationView().get_permissions()[0].has_permission(None, None)


def test_owner_writes_require_an_explicit_outer_transaction():
    with pytest.raises(RuntimeError, match="transacción"):
        create_registration_account(email="persona@example.invalid", password="no-se-usa")
    with pytest.raises(RuntimeError, match="transacción"):
        enqueue_initial_confirmation(intent=None, operation=None)


@pytest.mark.parametrize("changes", [{"operation": None}, {"policy": None}])
def test_application_refuses_client_shaped_context_or_policy_before_any_write(changes):
    from datetime import UTC, datetime

    args = dict(
        email="persona@example.invalid",
        password="no-se-usa",
        operation=OperationContext.start(clock=FixedClock(datetime(2026, 11, 9, tzinfo=UTC))),
    )
    with pytest.raises(TypeError):
        register_account(**{**args, **changes})
