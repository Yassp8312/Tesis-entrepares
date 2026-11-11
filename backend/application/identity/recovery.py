"""API010/095–097: revisión humana autorizada, sin credenciales para el encargado."""

from uuid import UUID

from django.db import transaction

from core.correlation import OperationContext
from modules.access.contracts import (
    AccessFacts,
    Action,
    ActorFacts,
    Condition,
    ContextFacts,
    ContextKind,
    DecisionCode,
    ResourceFacts,
    ResourceKind,
    RestrictionContext,
    RestrictionFacts,
)
from modules.access.policies import authorize
from modules.access.selectors.recovery import get_recovery_authority
from modules.audit import commands as audit_commands
from modules.audit.contracts import (
    ActorKind,
    AuditEntry,
    AuditProjection,
    AuditReason,
    AuditState,
)
from modules.audit.contracts import (
    ContextKind as AuditContext,
)
from modules.identity.commands import recovery as owner
from modules.identity.commands.password_reset import request_password_reset
from modules.identity.contracts.password_reset import PasswordResetPolicy
from modules.identity.contracts.recovery import RecoveryFailure, RecoveryProtocol
from modules.identity.password_reset_signing import PasswordResetSigner
from modules.identity.selectors import get_account_state, lock_account_states
from modules.identity.selectors.recovery import get_recovery, list_recoveries, resolve_claim
from modules.moderation.selectors import get_account_restrictions
from modules.notifications.commands.identity import enqueue_password_reset
from modules.notifications.contracts.identity import PasswordResetIntent

RECOVERY_MESSAGE = (
    "Tu solicitud se ha recibido. Si corresponde, recibirás indicaciones por la vía acordada."
)


def _context(operation):
    if not isinstance(operation, OperationContext):
        raise TypeError("Se requiere un contexto interno de operación.")


def _audit(*, request_id, operation, decision=None, reviewer_id=None, account_id=None):
    audit_commands.append_event(
        entry=AuditEntry(
            ActorKind.SYSTEM if reviewer_id is None else ActorKind.ACCOUNT,
            AuditContext.SYSTEM if reviewer_id is None else AuditContext.PERSONAL,
            "identity.recovery.request" if decision is None else "identity.recovery.review",
            "identity.recovery_request",
            request_id,
            actor_account_id=reviewer_id,
            reason={"approved": AuditReason.APPROVED, "rejected": AuditReason.REJECTED}.get(
                decision,
                AuditReason.CREATED,
            ),
            after_state=AuditProjection(
                status=AuditState(decision or "pending"),
                related_resource_id=account_id,
            ),
        ),
        operation=operation,
    )


def submit_recovery(*, claimed_email, reply_contact, statement, operation):
    _context(operation)
    with transaction.atomic():
        request_id = owner.create_recovery(
            claimed_email=claimed_email,
            reply_contact=reply_contact,
            statement=statement,
            operation=operation,
        )
        _audit(request_id=request_id, operation=operation)
    return RECOVERY_MESSAGE


def _authorize(*, reviewer_id, protocol, operation, accounts, request_id=None, lock=True):
    if type(protocol) is not RecoveryProtocol:
        raise TypeError("Se requiere el procedimiento interno.")
    protocol.__post_init__()
    actor = next((item for item in accounts if item.account_id == reviewer_id), None)
    if actor is None or not actor.is_active:
        raise RecoveryFailure("FORBIDDEN")
    capabilities, grants = get_recovery_authority(lock=lock)
    restrictions = tuple(
        RestrictionFacts(
            item.account_id,
            item.capability_code,
            RestrictionContext(item.context),
            item.starts_at,
            item.ends_at,
            item.revoked_at,
            item.is_ban,
        )
        for item in get_account_restrictions(account_id=reviewer_id)
    )
    result = authorize(
        action=Action.RECOVERY_REVIEW,
        actor=ActorFacts(account_id=reviewer_id, is_active=True),
        context=ContextFacts(ContextKind.PERSONAL),
        resource=ResourceFacts(ResourceKind.RECOVERY_REQUEST, id=request_id),
        facts=AccessFacts(
            capabilities=capabilities,
            grants=grants,
            restrictions=restrictions,
            trusted_root_ids=protocol.trusted_root_ids,
            configured_conditions=frozenset({Condition.RECOVERY_PROTOCOL})
            if protocol.reference
            else frozenset(),
        ),
        now=operation.now(),
    )
    if not result:
        raise RecoveryFailure(
            "POLICY_NOT_CONFIGURED"
            if result.code is DecisionCode.CONDITION_REQUIRED
            else "FORBIDDEN"
        )


def _reviewer(reviewer_id, operation):
    _context(operation)
    if reviewer_id is None:
        raise RecoveryFailure("AUTH_REQUIRED")
    if not isinstance(reviewer_id, UUID):
        raise TypeError("Se requiere una referencia interna de cuenta.")


def review_queue(*, reviewer_id, protocol, operation, page=1, page_size=20):
    _reviewer(reviewer_id, operation)
    with transaction.atomic():
        accounts = lock_account_states(account_ids=(reviewer_id,))
        _authorize(
            reviewer_id=reviewer_id, protocol=protocol, operation=operation, accounts=accounts
        )
        return list_recoveries(page=page, page_size=page_size)


def review_detail(*, reviewer_id, request_id, protocol, operation):
    _reviewer(reviewer_id, operation)
    with transaction.atomic():
        accounts = lock_account_states(account_ids=(reviewer_id,))
        _authorize(
            reviewer_id=reviewer_id,
            protocol=protocol,
            operation=operation,
            accounts=accounts,
            request_id=request_id,
        )
        return get_recovery(request_id=request_id)


def decide_recovery(*, reviewer_id, request_id, decision, reason, protocol, signer, operation):
    _reviewer(reviewer_id, operation)
    reason = owner.validate_decision(decision=decision, reason=reason)
    # Prelectura autorizada sin bloqueos ni escrituras para reunir anclas M01.
    # No reutilizar review_detail: una atomic exterior retendría sus bloqueos
    # y alteraría el orden cuenta/catálogo/concesión/expediente de la decisión.
    reviewer = get_account_state(account_id=reviewer_id)
    _authorize(
        reviewer_id=reviewer_id,
        protocol=protocol,
        operation=operation,
        accounts=(reviewer,) if reviewer else (),
        request_id=request_id,
        lock=False,
    )
    before = get_recovery(request_id=request_id)
    target_id = (
        resolve_claim(claimed_email=before.claimed_email) if decision == "approved" else None
    )
    if decision == "approved" and (target_id is None or target_id == reviewer_id):
        raise RecoveryFailure("STATE_CONFLICT")
    if decision == "approved" and type(signer) is not PasswordResetSigner:
        raise TypeError("La aprobación requiere la firma interna de restablecimiento.")
    with transaction.atomic():
        ids = (reviewer_id, target_id) if target_id else (reviewer_id,)
        accounts = lock_account_states(account_ids=ids)
        _authorize(
            reviewer_id=reviewer_id,
            protocol=protocol,
            operation=operation,
            accounts=accounts,
            request_id=request_id,
        )
        record = get_recovery(request_id=request_id, lock=True)
        if record != before or record.status != "pending":
            raise RecoveryFailure("STATE_CONFLICT")
        if decision == "approved":
            if not any(item.account_id == target_id and item.is_active for item in accounts):
                raise RecoveryFailure("STATE_CONFLICT")
            if resolve_claim(claimed_email=record.claimed_email) != target_id:
                raise RecoveryFailure("STATE_CONFLICT")
            owner.restore_destination(
                account_id=target_id,
                claimed_email=record.claimed_email,
                destination=record.reply_contact,
                operation=operation,
            )
            data = request_password_reset(
                email=record.reply_contact,
                policy=PasswordResetPolicy(key_version=signer.active_version),
                operation=operation,
            )
            if data is None or data.account_id != target_id:
                raise RecoveryFailure("STATE_CONFLICT")
            enqueue_password_reset(
                intent=PasswordResetIntent(data.challenge_id, data.account_id, data.email_snapshot),
                operation=operation,
            )
        result = owner.record_decision(
            record=record,
            decision=decision,
            reason=reason,
            reviewer_id=reviewer_id,
            account_id=target_id,
            operation=operation,
        )
        # La derivación de la nueva credencial puede atravesar el fin de vigencia.
        _authorize(
            reviewer_id=reviewer_id,
            protocol=protocol,
            operation=operation,
            accounts=accounts,
            request_id=request_id,
        )
        _audit(
            request_id=request_id,
            operation=operation,
            decision=decision,
            reviewer_id=reviewer_id,
            account_id=target_id,
        )
        return result
