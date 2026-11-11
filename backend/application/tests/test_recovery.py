"""Contratos cerrados y configuración del procedimiento acordado con el promotor."""

from uuid import uuid4

import pytest

from api.v1.recovery import RecoveryDecisionInput, RecoveryInput, record_payload
from config.recovery import recovery_protocol
from modules.identity.commands.recovery import recovery_email, validate_decision
from modules.identity.contracts.recovery import (
    PROCEDURE,
    RecoveryFailure,
    RecoveryProtocol,
    RecoveryRecord,
)
from modules.identity.contracts.registration import RegistrationInputError

from .test_password_reset import NOW

INPUT = {
    "claimed_email": "old@example.invalid",
    "reply_contact": "new@example.invalid",
    "statement": "Caso sintético: perdí acceso al correo anterior.",
}
REASON = "Caso sintético: revisión presencial, identidad contrastada y control del nuevo correo comprobado mediante respuesta supervisada."


@pytest.mark.parametrize("field", list(INPUT))
@pytest.mark.parametrize("value", [None, True, 123, [], {}, "", "   "])
def test_input_requires_nonblank_strings(field, value):
    serializer = RecoveryInput(data={**INPUT, field: value})
    assert not serializer.is_valid() and field in serializer.errors


@pytest.mark.parametrize(
    "field,limit", [("claimed_email", 254), ("reply_contact", 254), ("statement", 5000)]
)
def test_input_limits(field, limit):
    serializer = RecoveryInput(data={**INPUT, field: "x" * (limit + 1)})
    assert not serializer.is_valid() and field in serializer.errors


@pytest.mark.parametrize(
    "field",
    ["account_id", "status", "decided_by", "email_verified", "protocol", "trusted_root_ids"],
)
def test_intake_cannot_assert_authority_or_identity(field):
    serializer = RecoveryInput(data={**INPUT, field: str(uuid4())})
    assert not serializer.is_valid() and field in serializer.errors


def test_decision_contract_has_no_alternative_destination_or_identity():
    for extra in ("account_id", "reply_contact", "token", "email_verified", "is_staff", "protocol"):
        serializer = RecoveryDecisionInput(
            data={"decision": "approved", "reason": REASON, extra: "x"}
        )
        assert not serializer.is_valid() and extra in serializer.errors
    for decision in ("approved", "rejected"):
        serializer = RecoveryDecisionInput(data={"decision": decision, "reason": REASON})
        assert serializer.is_valid(), serializer.errors
        assert validate_decision(**serializer.validated_data) == REASON


@pytest.mark.parametrize(
    "value", [None, False, 1, [], "", "invalid", "new@example.invalid\nBCC:x@example.invalid"]
)
def test_owner_rechecks_email(value):
    with pytest.raises(RegistrationInputError):
        recovery_email(value, "reply_contact")


@pytest.mark.parametrize(
    "decision,reason",
    [("pending", REASON), (True, REASON), ("approved", ""), ("rejected", "x" * 5001)],
)
def test_owner_rechecks_decision(decision, reason):
    with pytest.raises(RegistrationInputError):
        validate_decision(decision=decision, reason=reason)


@pytest.mark.parametrize(
    "reference,roots",
    [("arbitrary", []), (PROCEDURE, ["not-a-uuid"]), (PROCEDURE, "not-a-list"), (True, [])],
)
def test_bad_configuration_is_closed(settings, reference, roots):
    settings.RECOVERY_PROCEDURE = reference
    settings.RECOVERY_TRUSTED_ROOT_IDS = roots
    with pytest.raises(RecoveryFailure) as error:
        recovery_protocol()
    assert error.value.code == "POLICY_NOT_CONFIGURED"


def test_configuration_requires_explicit_grant_roots(settings):
    root = uuid4()
    settings.RECOVERY_PROCEDURE = PROCEDURE
    settings.RECOVERY_TRUSTED_ROOT_IDS = [str(root)]
    assert recovery_protocol() == RecoveryProtocol(PROCEDURE, frozenset({root}))
    settings.RECOVERY_PROCEDURE = ""
    assert recovery_protocol().reference == ""


def test_private_record_repr_and_exact_response_projection():
    record = RecoveryRecord(
        uuid4(),
        INPUT["claimed_email"],
        None,
        INPUT["reply_contact"],
        INPUT["statement"],
        "pending",
        None,
        None,
        None,
        NOW,
    )
    assert all(value not in repr(record) for value in INPUT.values())
    assert set(record_payload(record)) == {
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
