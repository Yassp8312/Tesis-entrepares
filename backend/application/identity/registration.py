"""Alta ordinaria atómica; mismo recibo para cuenta nueva y dirección existente."""

from dataclasses import dataclass

from django.db import transaction

from core.correlation import OperationContext
from modules.audit import commands as audit_commands
from modules.audit.contracts import (
    ActorKind,
    AuditEntry,
    AuditProjection,
    AuditReason,
    AuditState,
    ContextKind,
)
from modules.identity.commands import registration as identity_commands
from modules.identity.contracts.registration import EmailConfirmationPolicy
from modules.notifications.commands import identity as notification_commands
from modules.notifications.contracts.identity import EmailConfirmationIntent

REGISTRATION_MESSAGE = (
    "Si el registro procede, recibirás indicaciones en tu correo. "
    "Si ya tienes una cuenta, puedes entrar o solicitar recuperar el acceso."
)


@dataclass(frozen=True, slots=True)
class RegistrationReceipt:
    message: str = REGISTRATION_MESSAGE


def register_account(
    *, email: str, password: str, operation: OperationContext, policy=EmailConfirmationPolicy()
) -> RegistrationReceipt:
    if not isinstance(operation, OperationContext) or type(policy) is not EmailConfirmationPolicy:
        raise TypeError("El alta requiere contexto y política del servidor.")
    policy.__post_init__()
    with transaction.atomic():
        account = identity_commands.create_registration_account(email=email, password=password)
        if account is not None:
            challenge = identity_commands.create_initial_confirmation(
                account_id=account.account_id, policy=policy, operation=operation
            )
            # La persona no está autenticada. Se registra la automatización del
            # servidor, no una acción atribuida a una identidad ya acreditada.
            audit_commands.append_event(
                entry=AuditEntry(
                    ActorKind.SYSTEM,
                    ContextKind.SYSTEM,
                    "identity.account.register",
                    "identity.account",
                    account.account_id,
                    reason=AuditReason.CREATED,
                    after_state=AuditProjection(
                        status=AuditState.ACTIVE, related_resource_id=challenge.challenge_id
                    ),
                ),
                operation=operation,
            )
            notification_commands.enqueue_initial_confirmation(
                intent=EmailConfirmationIntent(
                    challenge.challenge_id, account.account_id, account.email
                ),
                operation=operation,
            )
    # Un recibo retornado dentro de una atomic exterior todavía puede revertirse.
    # No revela UUID, existencia, firmas, privilegios ni resultado de entrega.
    return RegistrationReceipt()
