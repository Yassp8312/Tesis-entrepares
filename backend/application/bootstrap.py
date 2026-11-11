"""SYS03: incorporación inicial fuera de HTTP, autenticada, atómica e idempotente."""

from django.db import transaction

from core.correlation import OperationContext
from modules.academics.selectors.bootstrap import lock_bootstrap_scope
from modules.access.commands.bootstrap import create_bootstrap_grant
from modules.access.contracts import ScopeKind
from modules.access.contracts.bootstrap import BootstrapAuthorization, BootstrapFailure
from modules.audit.commands import append_event
from modules.audit.contracts import (
    ActorKind,
    AuditEntry,
    AuditProjection,
    AuditReason,
    AuditState,
    ContextKind,
)
from modules.audit.selectors.bootstrap import matches_bootstrap_evidence
from modules.identity.commands.bootstrap import authenticate_bootstrap_operator
from modules.identity.selectors import lock_account_states


def _live(spec, operation):
    now = operation.now()
    if now < spec.valid_from or (spec.valid_until is not None and now >= spec.valid_until):
        raise BootstrapFailure("state")


def bootstrap_authority(*, authorization, operator_password, operation):
    if type(authorization) is not BootstrapAuthorization or not isinstance(
        operation, OperationContext
    ):
        raise TypeError("Se requieren autorización y contexto internos.")
    authorization.__post_init__()
    spec = authorization
    with transaction.atomic():
        accounts = lock_account_states(account_ids=(spec.operator_id, spec.account_id))
        if {row.account_id for row in accounts if row.is_active} != {
            spec.operator_id,
            spec.account_id,
        }:
            raise BootstrapFailure("credentials")
        if not authenticate_bootstrap_operator(
            account_id=spec.operator_id, password=operator_password
        ):
            raise BootstrapFailure("credentials")
        _live(spec, operation)
        if spec.scope.kind is ScopeKind.ACADEMIC and not lock_bootstrap_scope(
            scope_id=spec.scope.reference_id
        ):
            raise BootstrapFailure("scope")
        receipt = create_bootstrap_grant(authorization=spec, operation=operation)
        if not receipt.created and not matches_bootstrap_evidence(
            grant_id=spec.grant_id,
            operator_id=spec.operator_id,
            evidence_id=spec.evidence_id,
            digest=spec.digest,
        ):
            raise BootstrapFailure("state")
        _live(spec, operation)
        append_event(
            entry=AuditEntry(
                ActorKind.ACCOUNT,
                ContextKind.PERSONAL,
                "access.bootstrap.create" if receipt.created else "access.bootstrap.replay",
                "access.grant",
                receipt.grant_id,
                actor_account_id=spec.operator_id,
                academic_scope_id=spec.scope.reference_id,
                reason=AuditReason.CREATED if receipt.created else AuditReason.UPDATED,
                after_state=AuditProjection(
                    status=AuditState.ACTIVE,
                    related_resource_id=spec.account_id,
                    authorization_id=spec.evidence_id,
                    authorization_sha256=spec.digest,
                ),
            ),
            operation=operation,
        )
        return receipt
