"""API006/007: control de correo y respaldo son efectos distintos de una misma atomic."""

from dataclasses import dataclass

from django.db import transaction

from core.correlation import OperationContext
from modules.academics.commands.confirmation import apply_automatic_backing
from modules.academics.contracts.confirmation import AutomaticBackingEvidence
from modules.academics.selectors import get_personal_verification
from modules.academics.selectors.confirmation import lock_recognized_domain
from modules.audit import commands as audit_commands
from modules.audit.contracts import (
    ActorKind,
    AuditEntry,
    AuditProjection,
    AuditReason,
    AuditState,
    ContextKind,
)
from modules.identity.commands import confirmation as identity_commands
from modules.identity.contracts.confirmation import InvalidConfirmation
from modules.identity.contracts.registration import EmailConfirmationPolicy
from modules.identity.selectors import lock_account_states
from modules.identity.selectors.sessions import get_account_identity
from modules.identity.signing import ConfirmationSigner
from modules.notifications.commands.identity import enqueue_initial_confirmation
from modules.notifications.contracts.identity import EmailConfirmationIntent

CONFIRMATION_REQUEST_MESSAGE = (
    "Si tu correo necesita confirmación, recibirás indicaciones en esa dirección."
)


@dataclass(frozen=True, slots=True)
class EmailConfirmationResult:
    email_confirmed: bool
    personal_verified: bool
    automatic_verification_applied: bool


def _audit(*, account_id, challenge_id, operation, action, actor=False, backing_id=None):
    audit_commands.append_event(
        entry=AuditEntry(
            ActorKind.ACCOUNT if actor else ActorKind.SYSTEM,
            ContextKind.PERSONAL if actor else ContextKind.SYSTEM,
            action,
            "identity.email_challenge",
            challenge_id,
            actor_account_id=account_id if actor else None,
            reason=AuditReason.APPROVED if action.endswith("consume") else AuditReason.CREATED,
            after_state=AuditProjection(related_resource_id=backing_id or account_id),
        ),
        operation=operation,
    )


def request_email_confirmation(
    *, account_id, signer: ConfirmationSigner, operation: OperationContext
):
    if type(signer) is not ConfirmationSigner or not isinstance(operation, OperationContext):
        raise TypeError("Se requieren firma y contexto del servidor.")
    with transaction.atomic():
        states = lock_account_states(account_ids=(account_id,))
        if not states or not states[0].is_active:
            raise InvalidConfirmation()
        identity = get_account_identity(account_id=account_id, now=operation.now())
        if identity.email_confirmed:
            return CONFIRMATION_REQUEST_MESSAGE
        data, created = identity_commands.request_confirmation(
            account_id=account_id,
            policy=EmailConfirmationPolicy(key_version=signer.active_version),
            operation=operation,
        )
        if created:
            enqueue_initial_confirmation(
                intent=EmailConfirmationIntent(data.challenge_id, account_id, data.email_snapshot),
                operation=operation,
            )
            _audit(
                account_id=account_id,
                challenge_id=data.challenge_id,
                operation=operation,
                action="identity.email_confirmation.request",
                actor=True,
            )
    return CONFIRMATION_REQUEST_MESSAGE


def consume_email_confirmation(
    *,
    token: str,
    signer: ConfirmationSigner,
    operation: OperationContext,
    domain_procedure_reference: str | None = None,
) -> EmailConfirmationResult:
    if type(signer) is not ConfirmationSigner or not isinstance(operation, OperationContext):
        raise TypeError("Se requieren firma y contexto del servidor.")
    if domain_procedure_reference is not None and (
        type(domain_procedure_reference) is not str
        or not domain_procedure_reference.strip()
        or len(domain_procedure_reference) > 1000
    ):
        raise ValueError("El procedimiento PB03 debe ser una referencia interna explícita.")
    claims = signer.verify(token)
    with transaction.atomic():
        # Orden compartido: cuenta -> dominio (si aplica) -> comprobación -> respaldo.
        accounts = lock_account_states(account_ids=(claims.account_id,))
        if not accounts or not accounts[0].is_active:
            raise InvalidConfirmation()
        domain_id = (
            lock_recognized_domain(email=accounts[0].email) if domain_procedure_reference else None
        )
        confirmed = identity_commands.consume_confirmation(claims=claims, operation=operation)
        backing_id = None
        if domain_id is not None:
            backing_id = apply_automatic_backing(
                evidence=AutomaticBackingEvidence(
                    confirmed.account_id,
                    confirmed.challenge_id,
                    domain_id,
                    confirmed.consumed_at,
                    domain_procedure_reference,
                )
            )
        _audit(
            account_id=confirmed.account_id,
            challenge_id=confirmed.challenge_id,
            operation=operation,
            action="identity.email_confirmation.consume",
            backing_id=backing_id,
        )
        if backing_id is not None:
            audit_commands.append_event(
                entry=AuditEntry(
                    ActorKind.SYSTEM,
                    ContextKind.SYSTEM,
                    "academics.verification.automatic",
                    "academics.personal_verification",
                    backing_id,
                    reason=AuditReason.APPROVED,
                    after_state=AuditProjection(
                        status=AuditState.APPROVED, related_resource_id=domain_id
                    ),
                ),
                operation=operation,
            )
        verification = get_personal_verification(account_id=confirmed.account_id)
        return EmailConfirmationResult(True, verification.is_verified, backing_id is not None)
