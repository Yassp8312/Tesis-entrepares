"""API008/009: destino controlado y consumo atómico, sin autenticación implícita."""

from django.db import transaction

from core.correlation import OperationContext
from modules.audit import commands as audit_commands
from modules.audit.contracts import ActorKind, AuditEntry, AuditProjection, AuditReason, ContextKind
from modules.identity.commands import password_reset as identity_commands
from modules.identity.contracts.password_reset import PasswordResetPolicy
from modules.identity.password_reset_signing import PasswordResetSigner
from modules.identity.selectors import lock_account_states
from modules.notifications.commands.identity import enqueue_password_reset
from modules.notifications.contracts.identity import PasswordResetIntent

PASSWORD_RESET_MESSAGE = (
    "Si hay una cuenta que pueda recuperar el acceso por ese correo, recibirás indicaciones."
)


def _audit(*, account_id, challenge_id, operation, action):
    audit_commands.append_event(
        entry=AuditEntry(
            ActorKind.SYSTEM,
            ContextKind.SYSTEM,
            action,
            "identity.email_challenge",
            challenge_id,
            reason=AuditReason.CREATED if action.endswith("request") else AuditReason.UPDATED,
            after_state=AuditProjection(related_resource_id=account_id),
        ),
        operation=operation,
    )


def request_password_reset(*, email, signer: PasswordResetSigner, operation: OperationContext):
    if type(signer) is not PasswordResetSigner or not isinstance(operation, OperationContext):
        raise TypeError("Se requieren firma y contexto internos.")
    with transaction.atomic():
        data = identity_commands.request_password_reset(
            email=email,
            policy=PasswordResetPolicy(key_version=signer.active_version),
            operation=operation,
        )
        if data is not None:
            enqueue_password_reset(
                intent=PasswordResetIntent(data.challenge_id, data.account_id, data.email_snapshot),
                operation=operation,
            )
            _audit(
                account_id=data.account_id,
                challenge_id=data.challenge_id,
                operation=operation,
                action="identity.password_reset.request",
            )
    return PASSWORD_RESET_MESSAGE


def consume_password_reset(*, token, new_password, signer, operation):
    if type(signer) is not PasswordResetSigner or not isinstance(operation, OperationContext):
        raise TypeError("Se requieren firma y contexto internos.")
    claims = signer.verify(token)
    with transaction.atomic():
        lock_account_states(account_ids=(claims.account_id,))
        receipt = identity_commands.consume_password_reset(
            claims=claims,
            new_password=new_password,
            signer=signer,
            operation=operation,
        )
        _audit(
            account_id=receipt.account_id,
            challenge_id=receipt.challenge_id,
            operation=operation,
            action="identity.password_reset.consume",
        )
