"""M01 posee el expediente, el cambio de correo y la revocación de credenciales."""

import secrets

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, connection, transaction

from modules.identity.contracts.recovery import PROCEDURE, RecoveryFailure
from modules.identity.contracts.registration import RegistrationInputError, RegistrationIssue
from modules.identity.models import Account, EmailChallenge, RecoveryRequest
from modules.identity.selectors.recovery import get_recovery


def _atomic():
    if not connection.in_atomic_block:
        raise RuntimeError("La recuperación requiere transacción del coordinador.")


def _text(value, name, limit):
    if type(value) is not str or not value.strip() or len(value.strip()) > limit:
        raise RegistrationInputError((RegistrationIssue(name, "invalid"),))
    return value.strip()


def recovery_email(value, field):
    value = _text(value, field, 254)
    try:
        validate_email(value)
    except ValidationError:
        raise RegistrationInputError((RegistrationIssue(field, "invalid"),)) from None
    return value


def create_recovery(*, claimed_email, reply_contact, statement, operation):
    _atomic()
    claimed_email = recovery_email(claimed_email, "claimed_email")
    # El procedimiento adoptado concreta el contacto de respuesta como nuevo correo.
    reply_contact = recovery_email(reply_contact, "reply_contact")
    statement = _text(statement, "statement", 5000)
    return RecoveryRequest.objects.create(
        claimed_email=claimed_email,
        reply_contact=reply_contact,
        statement=statement,
        created_at=operation.now(),
    ).pk


def validate_decision(*, decision, reason):
    if type(decision) is not str or decision not in ("approved", "rejected"):
        raise RegistrationInputError((RegistrationIssue("decision", "invalid"),))
    return _text(reason, "reason", 5000)


def record_decision(*, record, decision, reason, reviewer_id, account_id, operation):
    _atomic()
    reason = validate_decision(decision=decision, reason=reason)
    if record.status != "pending":
        raise RecoveryFailure("STATE_CONFLICT")
    now = operation.now()
    RecoveryRequest.objects.filter(pk=record.id).update(
        status=decision,
        account_id=account_id,
        decided_by_id=reviewer_id,
        decided_at=now,
        decision_reason=f"[{PROCEDURE}] {reason}",
        updated_at=now,
    )
    return get_recovery(request_id=record.id)


def restore_destination(*, account_id, claimed_email, destination, operation):
    """Solo tras la atestación del encargado; jamás una autorización por texto del alta."""
    _atomic()
    destination = recovery_email(destination, "reply_contact")
    account = Account.objects.get(pk=account_id)
    if not account.is_active or account.email.lower() != claimed_email.lower():
        raise RecoveryFailure("STATE_CONFLICT")
    if account.email.lower() == destination.lower():
        raise RecoveryFailure("STATE_CONFLICT")
    account.email = destination
    # Secreto transitorio, nunca entregado ni persistido en claro. El hash nativo
    # revoca sesiones anteriores y permite utilizar el consumo único de T05.
    account.set_password(secrets.token_urlsafe(48))
    try:
        with transaction.atomic():
            account.save(update_fields=("email", "password"))
    except IntegrityError as error:
        cause = error.__cause__
        if (
            getattr(cause, "sqlstate", None) == "23505"
            and getattr(getattr(cause, "diag", None), "constraint_name", None) == "uq_t01_01"
        ):
            raise RecoveryFailure("STATE_CONFLICT") from None
        raise
    EmailChallenge.objects.filter(
        account_id=account_id,
        consumed_at__isnull=True,
        invalidated_at__isnull=True,
    ).update(invalidated_at=operation.now())
