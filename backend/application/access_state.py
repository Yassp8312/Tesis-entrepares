"""API011: reconstruye derechos propios bajo anclas; GET no concede ni audita."""

from uuid import UUID

from django.db import transaction

from application.identity.sessions import SessionRequired
from core.correlation import OperationContext
from modules.academics.selectors import get_personal_verification
from modules.academics.selectors.access import lock_access_scopes
from modules.access.contracts import (
    AccessFacts,
    ActorFacts,
    RepresentationFacts,
    RestrictionContext,
    RestrictionFacts,
    ScopeKind,
)
from modules.access.contracts.projection import AccessProjectionPolicy
from modules.access.projection import project_access_state
from modules.access.selectors.state import get_access_grants
from modules.identity.selectors import lock_account_states
from modules.moderation.selectors import get_account_restrictions
from modules.organizations.selectors.access import lock_own_representations


def current_access_state(*, gateway, policy, operation):
    if type(policy) is not AccessProjectionPolicy or not isinstance(operation, OperationContext):
        raise TypeError("Se requieren política y contexto internos del servidor.")
    policy.__post_init__()
    account_id = gateway.current_account_id()
    if not isinstance(account_id, UUID):
        raise SessionRequired()
    with transaction.atomic():
        accounts = lock_account_states(account_ids=(account_id,))
        if not accounts or not accounts[0].is_active or gateway.current_account_id() != account_id:
            raise SessionRequired()
        _, preview = get_access_grants(account_id=account_id)
        scopes = lock_access_scopes(
            scope_ids=tuple(
                row.scope.reference_id for row in preview if row.scope.kind is ScopeKind.ACADEMIC
            )
        )
        representations = lock_own_representations(account_id=account_id)
        capabilities, grants = get_access_grants(account_id=account_id, lock=True)
        restrictions = tuple(
            RestrictionFacts(
                row.account_id,
                row.capability_code,
                RestrictionContext(row.context),
                row.starts_at,
                row.ends_at,
                row.revoked_at,
                row.is_ban,
            )
            for row in get_account_restrictions(account_id=account_id, lock=True)
        )
        verification = get_personal_verification(account_id=account_id)
        if verification is None:
            raise SessionRequired()
        recovery_ids = frozenset(
            row.id for row in grants if row.capability_code == "identity.recovery.review"
        )
        # T06 usa su propio conjunto de confianza. La orientación debe reflejar
        # exactamente esa fuente, sin aceptar ni prestar raíces de otra rama.
        roots = (policy.trusted_root_ids - recovery_ids) | frozenset(
            row.id
            for row in grants
            if row.id in policy.recovery_root_ids
            and row.capability_code == "identity.recovery.review"
        )
        facts = AccessFacts(
            capabilities=capabilities,
            grants=grants,
            academic_scopes=scopes,
            representations=tuple(
                RepresentationFacts(
                    account_id, row.organization_id, row.organization_verified, row.created_at
                )
                for row in representations
            ),
            restrictions=restrictions,
            trusted_root_ids=roots,
            configured_conditions=policy.configured_conditions,
            allowed_audit_types=policy.allowed_audit_types,
        )
        return project_access_state(
            actor=ActorFacts(
                account_id=account_id, is_active=True, personal_verified=verification.is_verified
            ),
            facts=facts,
            representations=representations,
            now=operation.now(),
        )
