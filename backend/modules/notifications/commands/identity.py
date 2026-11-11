"""M09 escribe la intención; no llama al transporte dentro de la transacción."""

from django.core.validators import validate_email
from django.db import connection

from core.correlation import OperationContext
from modules.notifications.contracts import ConfirmationOutboxState
from modules.notifications.contracts.identity import (
    EMAIL_CONFIRMATION_TEMPLATE,
    PASSWORD_RESET_TEMPLATE,
    EmailConfirmationIntent,
    PasswordResetIntent,
)
from modules.notifications.models import OutboxMessage


def enqueue_initial_confirmation(
    *, intent: EmailConfirmationIntent, operation: OperationContext
) -> ConfirmationOutboxState:
    if not connection.in_atomic_block:
        raise RuntimeError("La intención requiere la transacción del coordinador.")
    if type(intent) is not EmailConfirmationIntent or not isinstance(operation, OperationContext):
        raise TypeError("Se requieren intención y contexto internos.")
    intent.__post_init__()
    validate_email(intent.destination)
    message = OutboxMessage.objects.create(
        challenge_id=intent.challenge_id,
        recipient_account_id=intent.recipient_account_id,
        channel="email",
        destination=intent.destination,
        template_key=EMAIL_CONFIRMATION_TEMPLATE,
        payload={"challenge_id": str(intent.challenge_id)},
        idempotency_key=f"identity.email_confirmation:{intent.challenge_id}",
        available_at=operation.now(),
    )
    return ConfirmationOutboxState(
        message.pk, intent.challenge_id, message.status, message.template_key
    )


def enqueue_password_reset(*, intent: PasswordResetIntent, operation: OperationContext):
    if not connection.in_atomic_block:
        raise RuntimeError("La intención requiere la transacción del coordinador.")
    if type(intent) is not PasswordResetIntent or not isinstance(operation, OperationContext):
        raise TypeError("Se requieren intención y contexto internos.")
    intent.__post_init__()
    validate_email(intent.destination)
    message = OutboxMessage.objects.create(
        challenge_id=intent.challenge_id,
        recipient_account_id=intent.recipient_account_id,
        channel="email",
        destination=intent.destination,
        template_key=PASSWORD_RESET_TEMPLATE,
        payload={"challenge_id": str(intent.challenge_id)},
        idempotency_key=f"identity.password_reset:{intent.challenge_id}",
        available_at=operation.now(),
    )
    return ConfirmationOutboxState(
        message.pk, intent.challenge_id, message.status, message.template_key
    )
