"""Hechos vigentes de una persona para cualquier caso; M08 decide, application coordina.

Con `lock=True` retiene las anclas en el orden M01 → M03 → M04 → M08 → M07 hasta el
commit: una retirada confirmada antes impide la operación y otra posterior espera.
"""

from dataclasses import dataclass, field, replace
from uuid import UUID

from django.db import connection

from application.policy import OperationalPolicy
from core.correlation import OperationContext
from core.problems import Problem
from modules.academics.selectors import get_personal_verification
from modules.academics.selectors.access import lock_access_scopes
from modules.access.contracts import (
    AccessFacts,
    ActorFacts,
    ContextFacts,
    ContextKind,
    DecisionCode,
    RepresentationFacts,
    ResourceFacts,
    RestrictionContext,
    RestrictionFacts,
    Scope,
    ScopeKind,
)
from modules.access.policies import authorize, check_capability, scope_covers
from modules.access.selectors.state import get_access_grants
from modules.audit.commands import append_event
from modules.audit.contracts import ActorKind, AuditEntry, AuditProjection
from modules.audit.contracts import ContextKind as AuditContext
from modules.identity.selectors import get_account_state, lock_account_states
from modules.moderation.selectors import get_account_restrictions
from modules.organizations.selectors.access import lock_own_representations

PERSONAL = ContextFacts(ContextKind.PERSONAL)
_AUTHENTICATION = (DecisionCode.AUTHENTICATION_REQUIRED, DecisionCode.ACCOUNT_INACTIVE)


@dataclass(frozen=True, slots=True)
class Session:
    """Identidad de la sesión, política y correlación; no contiene permisos."""

    account_id: UUID | None
    policy: OperationalPolicy = field(repr=False)
    operation: OperationContext = field(repr=False)


@dataclass(frozen=True, slots=True)
class Authority:
    session: Session
    actor: ActorFacts
    facts: AccessFacts = field(repr=False)
    accounts: tuple = field(repr=False, default=())

    @property
    def account_id(self):
        return self.actor.account_id

    def now(self):
        return self.session.operation.now()

    def decide(self, action, resource, context=PERSONAL):
        return authorize(
            action=action,
            actor=self.actor,
            context=context,
            resource=resource,
            facts=self.facts,
            now=self.now(),
        )

    def require(self, action, resource, context=PERSONAL):
        decision = self.decide(action, resource, context)
        if decision:
            return
        if decision.code in _AUTHENTICATION:
            raise Problem("AUTH_REQUIRED")
        if decision.code is DecisionCode.CONDITION_REQUIRED:
            raise Problem("POLICY_NOT_CONFIGURED")
        # Un recurso ajeno no se distingue de uno inexistente.
        if decision.code in (DecisionCode.NOT_OWNER, DecisionCode.NOT_PUBLIC):
            raise Problem("NOT_FOUND")
        raise Problem("FORBIDDEN")

    def holds(self, capability, scope):
        return bool(
            check_capability(
                actor=self.actor,
                capability_code=capability,
                scope=scope,
                facts=self.facts,
                now=self.now(),
            )
        )

    def live_grants(self, capability):
        """Concesiones propias cuya cadena completa sigue siendo válida."""
        result = []
        for grant in self.facts.grants:
            if grant.account_id != self.account_id or grant.capability_code != capability:
                continue
            # Evalúa esta concesión por separado, junto con sus ancestros.
            only = replace(
                self.facts,
                grants=tuple(
                    row
                    for row in self.facts.grants
                    if row.id == grant.id
                    or row.account_id != self.account_id
                    or row.capability_code != capability
                ),
            )
            if check_capability(
                actor=self.actor,
                capability_code=capability,
                scope=grant.scope,
                facts=only,
                now=self.now(),
            ):
                result.append(grant)
        return tuple(result)

    def academic_reach(self, capability):
        """None significa alcance global; en otro caso, los ámbitos cubiertos."""
        reach = set()
        for grant in self.live_grants(capability):
            if grant.scope.kind is ScopeKind.GLOBAL:
                return None
            if grant.scope.kind is ScopeKind.ACADEMIC:
                reach.update(
                    item.id
                    for item in self.facts.academic_scopes
                    if scope_covers(
                        granted=grant.scope,
                        target=Scope(ScopeKind.ACADEMIC, item.id),
                        facts=self.facts,
                    )
                )
        return frozenset(reach)

    def audit(
        self,
        action_code,
        resource_kind,
        resource_id,
        *,
        reason=None,
        before=None,
        after=None,
        organization_id=None,
        academic_scope_id=None,
        related_id=None,
        revision=None,
    ):
        append_event(
            entry=AuditEntry(
                ActorKind.ACCOUNT,
                AuditContext.ORGANIZATION if organization_id else AuditContext.PERSONAL,
                action_code,
                resource_kind,
                resource_id,
                actor_account_id=self.account_id,
                organization_id=organization_id,
                academic_scope_id=academic_scope_id,
                reason=reason,
                before_state=AuditProjection(status=before) if before else None,
                after_state=AuditProjection(
                    status=after, related_resource_id=related_id, revision=revision
                ),
            ),
            operation=self.session.operation,
        )


def organization_context(organization_id):
    return ContextFacts(ContextKind.ORGANIZATION, organization_id) if organization_id else PERSONAL


def academic_scope(scope_id):
    return Scope(ScopeKind.ACADEMIC, scope_id)


def load_authority(session, *, lock=False, accounts=(), scopes=(), organizations=()):
    """Reconstruye los hechos desde sus propietarios; nunca los acepta del cliente."""
    if not isinstance(session, Session):
        raise TypeError("Se requiere una sesión interna.")
    account_id = session.account_id
    if account_id is None:
        raise Problem("AUTH_REQUIRED")
    if lock and not connection.in_atomic_block:
        raise RuntimeError("La autoridad de una escritura requiere transacción explícita.")
    if lock:
        locked = lock_account_states(account_ids=tuple({account_id, *accounts}))
        state = next((row for row in locked if row.account_id == account_id), None)
    else:
        locked, state = (), get_account_state(account_id=account_id)
    if state is None or not state.is_active:
        raise Problem("AUTH_REQUIRED")
    capabilities, preview = get_access_grants(account_id=account_id, catalog=True)
    graph = lock_access_scopes(
        scope_ids=tuple(
            {row.scope.reference_id for row in preview if row.scope.kind is ScopeKind.ACADEMIC}
            | {scope for scope in scopes if scope is not None}
        ),
        lock=lock,
    )
    representations = lock_own_representations(
        account_id=account_id, lock=lock, organization_ids=tuple(organizations)
    )
    grants = preview
    if lock:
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
        for row in get_account_restrictions(account_id=account_id, lock=lock)
    )
    verification = get_personal_verification(account_id=account_id)
    access = session.policy.access
    return Authority(
        session,
        ActorFacts(
            account_id=account_id,
            is_active=True,
            personal_verified=bool(verification and verification.is_verified),
        ),
        AccessFacts(
            capabilities=capabilities,
            grants=grants,
            academic_scopes=graph,
            representations=tuple(
                RepresentationFacts(
                    account_id, row.organization_id, row.organization_verified, row.created_at
                )
                for row in representations
            ),
            restrictions=restrictions,
            trusted_root_ids=access.trusted_root_ids,
            configured_conditions=access.configured_conditions,
            allowed_audit_types=access.allowed_audit_types,
        ),
        locked,
    )


def owned(kind, *, account_id=None, organization_id=None, **extra):
    """Recurso de contenido con titularidad exclusiva personal u organizacional."""
    return ResourceFacts(
        kind,
        owner_account_id=None if organization_id else account_id,
        owner_organization_id=organization_id,
        **extra,
    )
