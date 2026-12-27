"""SP05 y SP13: respaldo personal, dominios, ámbitos, delegaciones y distinciones."""

from django.db import transaction

from application.authority import academic_scope, load_authority
from core.problems import Problem, invalid
from modules.academics.commands import catalog as catalog_commands
from modules.academics.commands import records as commands
from modules.academics.selectors import catalog, records
from modules.access.commands import grants as grant_commands
from modules.access.contracts import (
    Action,
    Condition,
    ResourceFacts,
    ResourceKind,
    Scope,
    ScopeKind,
)
from modules.access.policies import scope_covers
from modules.access.selectors import grants as grant_selectors
from modules.audit.contracts import AuditReason, AuditState

REVIEW = "academics.verification.review"
AWARD = "academics.researcher.award"
REQUEST = "academics.researcher.request"


def _reason(decision):
    return AuditReason.APPROVED if decision == "approved" else AuditReason.REJECTED


def _scope(scope_id, path="academic_scope_id"):
    row = catalog.get_scope(scope_id)
    if row is None:
        raise invalid(path, "not_found", "El ámbito académico no existe.")
    return row


def _condition(session, condition):
    if not session.policy.has(condition):
        raise Problem("POLICY_NOT_CONFIGURED")


# Ámbitos -----------------------------------------------------------------------


def scopes(session, *, institution_id=None, page, page_size):
    load_authority(session)
    return catalog.list_scopes(institution_id=institution_id, page=page, page_size=page_size)


def create_scope(session, *, institution_id, parent_id, name, kind):
    with transaction.atomic():
        authority = load_authority(session, lock=True, scopes=(parent_id,))
        if parent_id:
            _scope(parent_id, "parent_id")
            authority.require(
                Action.ACADEMIC_SCOPE_MANAGE,
                ResourceFacts(ResourceKind.ACADEMIC_SCOPE, scope=academic_scope(parent_id)),
            )
        else:
            # Una raíz institucional solo la registra una facultad de alcance global.
            if not authority.holds("academics.scope.manage", Scope()):
                raise Problem("FORBIDDEN")
            _condition(session, Condition.ACADEMIC_GOVERNANCE)
        result = catalog_commands.create_scope(
            institution_id=institution_id, parent_id=parent_id, name=name, kind=kind
        )
        authority.audit(
            "academics.scope.create",
            "academics.scope",
            result["id"],
            reason=AuditReason.CREATED,
            academic_scope_id=result["id"],
        )
        return result


# Verificación personal ----------------------------------------------------------


def own_verifications(session, *, page, page_size):
    authority = load_authority(session)
    return records.own_verifications(
        account_id=authority.account_id, page=page, page_size=page_size
    )


def request_verification(session, *, academic_scope_id, evidence_reference=None):
    with transaction.atomic():
        authority = load_authority(session, lock=True, scopes=(academic_scope_id,))
        _scope(academic_scope_id)
        _condition(session, Condition.ACADEMIC_GOVERNANCE)
        if authority.actor.personal_verified:
            raise Problem("STATE_CONFLICT")
        lineage = [
            item.id
            for item in authority.facts.academic_scopes
            if scope_covers(
                granted=academic_scope(item.id),
                target=academic_scope(academic_scope_id),
                facts=authority.facts,
            )
        ]
        if not grant_selectors.has_live_reviewer(
            capability=REVIEW,
            scope_ids=lineage,
            now=authority.now(),
            exclude=authority.account_id,
        ):
            raise invalid(
                "academic_scope_id",
                "without_reviewer",
                "Este ámbito todavía no tiene quien revise. Elige el ámbito superior.",
            )
        result = commands.request_verification(
            account_id=authority.account_id,
            academic_scope_id=academic_scope_id,
            evidence_reference=evidence_reference,
        )
        authority.audit(
            "academics.verification.request",
            "academics.personal_verification",
            result["id"],
            reason=AuditReason.CREATED,
            after=AuditState.PENDING,
            academic_scope_id=academic_scope_id,
        )
        return result


def _reach(authority, capability):
    if not authority.live_grants(capability):
        raise Problem("FORBIDDEN")
    return authority.academic_reach(capability)


def review_queue(session, *, academic_scope_id=None, status=None, page, page_size):
    authority = load_authority(session)
    return records.list_verifications(
        scopes=_reach(authority, REVIEW),
        academic_scope_id=academic_scope_id,
        status=status,
        page=page,
        page_size=page_size,
    )


def _verification(verification_id):
    row = records.get_verification(verification_id)
    if row is None:
        raise Problem("NOT_FOUND")
    return row


def _require_review(authority, row):
    authority.require(
        Action.PERSONAL_VERIFICATION_REVIEW,
        ResourceFacts(
            ResourceKind.PERSONAL_VERIFICATION,
            id=row["id"],
            scope=academic_scope(row["academic_scope_id"]),
        ),
    )


def review_detail(session, *, verification_id):
    # La facultad se comprueba antes de revelar si el expediente existe.
    _reach(load_authority(session), REVIEW)
    row = _verification(verification_id)
    _require_review(load_authority(session, scopes=(row["academic_scope_id"],)), row)
    return row


def decide_verification(session, *, verification_id, decision, reason, evidence_reference=None):
    _reach(load_authority(session), REVIEW)
    before = _verification(verification_id)
    with transaction.atomic():
        authority = load_authority(
            session,
            lock=True,
            accounts=(before["account_id"],),
            scopes=(before["academic_scope_id"],),
        )
        _require_review(authority, before)
        _condition(session, Condition.ACADEMIC_GOVERNANCE)
        if before["account_id"] == authority.account_id:
            raise Problem("FORBIDDEN")
        result = commands.decide_verification(
            verification_id=verification_id,
            decision=decision,
            reason=reason,
            evidence_reference=evidence_reference,
            reviewer_id=authority.account_id,
            now=authority.now(),
        )
        authority.audit(
            "academics.verification.review",
            "academics.personal_verification",
            verification_id,
            reason=_reason(decision),
            before=AuditState.PENDING,
            after=AuditState(decision),
            academic_scope_id=before["academic_scope_id"],
            related_id=before["account_id"],
        )
        return result


# Dominios -----------------------------------------------------------------------


def _domain_authority(session, *, lock=False):
    authority = load_authority(session, lock=lock)
    authority.require(Action.DOMAIN_MANAGE, ResourceFacts(ResourceKind.DOMAIN))
    return authority


def domains(session, *, page, page_size):
    _domain_authority(session)
    return records.list_domains(page=page, page_size=page_size)


def propose_domain(session, **data):
    with transaction.atomic():
        authority = _domain_authority(session, lock=True)
        result = commands.propose_domain(**data)
        authority.audit(
            "academics.domain.propose",
            "academics.domain",
            result["id"],
            reason=AuditReason.CREATED,
            after=AuditState.PENDING,
        )
        return result


def decide_domain(session, *, domain_id, status, reason, evidence_reference):
    # El motivo se conserva junto al respaldo privado; auditoría guarda solo el código.
    with transaction.atomic():
        authority = _domain_authority(session, lock=True)
        before, result = commands.decide_domain(
            domain_id=domain_id,
            status=status,
            evidence_reference=f"{evidence_reference}\nMotivo: {reason}",
            reviewer_id=authority.account_id,
            now=authority.now(),
        )
        authority.audit(
            "academics.domain.decide",
            "academics.domain",
            domain_id,
            reason=AuditReason.APPROVED if status == "recognized" else AuditReason.WITHDRAWN,
            before=AuditState(before),
            after=AuditState(status),
        )
        return result


# Delegaciones -------------------------------------------------------------------


def _delegable(authority):
    """Concesiones raíz propias; quien recibió una delegación no la transmite."""
    codes = {row.code for row in authority.facts.capabilities if row.is_delegable}
    return [
        grant
        for code in sorted(codes)
        for grant in authority.live_grants(code)
        if grant.parent_grant_id is None
    ]


def _governor(session, *, lock=False, **anchors):
    authority = load_authority(session, lock=lock, **anchors)
    roots = _delegable(authority)
    if not roots:
        raise Problem("FORBIDDEN")
    return authority, roots


def delegable_capabilities(session, *, page, page_size):
    _, roots = _governor(session)
    return grant_selectors.list_capabilities(
        codes={grant.capability_code for grant in roots}, page=page, page_size=page_size
    )


def grants(session, *, academic_scope_id=None, page, page_size):
    authority, roots = _governor(session)
    return grant_selectors.list_grants(
        reaches={
            code: authority.academic_reach(code) for code in {row.capability_code for row in roots}
        },
        academic_scope_id=academic_scope_id,
        page=page,
        page_size=page_size,
    )


def _covering(roots, code, scope, authority, grant_id=None):
    for root in roots:
        if (
            root.capability_code == code
            and grant_id in (None, root.id)
            and scope_covers(granted=root.scope, target=scope, facts=authority.facts)
        ):
            return root
    return None


def delegate(
    session,
    *,
    account_id,
    capability_code,
    scope_kind,
    academic_scope_id,
    organization_id,
    parent_grant_id,
    valid_until,
):
    with transaction.atomic():
        authority, roots = _governor(
            session, lock=True, accounts=(account_id,), scopes=(academic_scope_id,)
        )
        _condition(session, Condition.ACADEMIC_GOVERNANCE)
        kind = ScopeKind(scope_kind)
        if kind is ScopeKind.ACADEMIC:
            _scope(academic_scope_id)
        expected = ScopeKind.GLOBAL if capability_code == "publications.highlight" else None
        if kind is ScopeKind.ORGANIZATION or expected is not None and kind is not expected:
            raise invalid("scope_kind", "unsupported", "La capacidad no admite este ámbito.")
        scope = Scope(kind, academic_scope_id)
        parent = _covering(roots, capability_code, scope, authority, parent_grant_id)
        if parent is None:
            raise Problem("FORBIDDEN")
        if account_id == authority.account_id:
            raise invalid("account_id", "self", "No puedes delegarte una facultad.")
        if not any(row.account_id == account_id and row.is_active for row in authority.accounts):
            raise invalid("account_id", "not_found", "La cuenta no existe o no está disponible.")
        now = authority.now()
        if valid_until is not None and valid_until <= now:
            raise invalid("valid_until", "past", "La fecha debe ser posterior a este momento.")
        if parent.valid_until is not None:
            if valid_until is not None and valid_until > parent.valid_until:
                raise invalid("valid_until", "too_late", "Supera la vigencia de tu facultad.")
            valid_until = valid_until or parent.valid_until
        result = grant_commands.create_delegation(
            parent=parent,
            account_id=account_id,
            scope=scope,
            valid_until=valid_until,
            granted_by=authority.account_id,
            now=now,
        )
        authority.audit(
            "access.grant.create",
            "access.grant",
            result["id"],
            reason=AuditReason.CREATED,
            after=AuditState.ACTIVE,
            academic_scope_id=academic_scope_id,
            related_id=account_id,
        )
        return result


def end_grant(session, *, grant_id, reason):
    _governor(session)
    before = grant_selectors.get_grant(grant_id)
    if before is None:
        raise Problem("NOT_FOUND")
    with transaction.atomic():
        authority, roots = _governor(
            session,
            lock=True,
            accounts=(before["account_id"],),
            scopes=(before["academic_scope_id"],),
        )
        scope = Scope(
            ScopeKind(before["scope_kind"]),
            before["academic_scope_id"] or before["organization_id"],
        )
        if _covering(roots, before["capability_code"], scope, authority) is None:
            raise Problem("NOT_FOUND")
        # Una raíz procede de la habilitación inicial y no se retira desde el navegador.
        if before["parent_grant_id"] is None:
            raise Problem("FORBIDDEN")
        result = grant_commands.end_grant(
            grant_id=grant_id, reason=reason, ended_by=authority.account_id, now=authority.now()
        )
        authority.audit(
            "access.grant.end",
            "access.grant",
            grant_id,
            reason=AuditReason.REVOKED,
            before=AuditState.ACTIVE,
            after=AuditState.CLOSED,
            academic_scope_id=before["academic_scope_id"],
            related_id=before["account_id"],
        )
        return result


# Distinción de investigador -------------------------------------------------------


def researcher_requests(session, *, page, page_size):
    authority = load_authority(session)
    if not (authority.live_grants(REQUEST) or authority.live_grants(AWARD)):
        raise Problem("FORBIDDEN")
    return records.list_requests(
        account_id=authority.account_id,
        scopes=authority.academic_reach(AWARD),
        page=page,
        page_size=page_size,
    )


def _researcher_authority(session, action, account_id, scope_id):
    authority = load_authority(session, lock=True, accounts=(account_id,), scopes=(scope_id,))
    authority.require(
        action, ResourceFacts(ResourceKind.RESEARCHER_REQUEST, scope=academic_scope(scope_id))
    )
    if account_id == authority.account_id:
        raise Problem("FORBIDDEN")
    if not any(row.account_id == account_id and row.is_active for row in authority.accounts):
        raise invalid("account_id", "not_found", "La cuenta no existe o no está disponible.")
    return authority


def request_researcher(session, *, account_id, academic_scope_id, justification):
    with transaction.atomic():
        _scope(academic_scope_id)
        authority = _researcher_authority(
            session, Action.RESEARCHER_REQUEST, account_id, academic_scope_id
        )
        result = commands.request_researcher(
            account_id=account_id,
            academic_scope_id=academic_scope_id,
            justification=justification,
            requested_by=authority.account_id,
        )
        authority.audit(
            "academics.researcher.request",
            "academics.researcher_request",
            result["id"],
            reason=AuditReason.CREATED,
            after=AuditState.PENDING,
            academic_scope_id=academic_scope_id,
            related_id=account_id,
        )
        return result


def decide_researcher(session, *, request_id, decision, reason):
    _reach(load_authority(session), AWARD)
    before = records.get_request(request_id)
    if before is None:
        raise Problem("NOT_FOUND")
    with transaction.atomic():
        authority = _researcher_authority(
            session, Action.RESEARCHER_AWARD, before["account_id"], before["academic_scope_id"]
        )
        result, award = commands.decide_researcher(
            request_id=request_id,
            decision=decision,
            reason=reason,
            reviewer_id=authority.account_id,
            now=authority.now(),
        )
        authority.audit(
            "academics.researcher.decide",
            "academics.researcher_request",
            request_id,
            reason=_reason(decision),
            before=AuditState.PENDING,
            after=AuditState(decision),
            academic_scope_id=before["academic_scope_id"],
            related_id=award["id"] if award else before["account_id"],
        )
        return result


def award_researcher(session, *, account_id, academic_scope_id, source_request_id, justification):
    with transaction.atomic():
        _scope(academic_scope_id)
        authority = _researcher_authority(
            session, Action.RESEARCHER_AWARD, account_id, academic_scope_id
        )
        result = commands.award_researcher(
            account_id=account_id,
            academic_scope_id=academic_scope_id,
            source_request_id=source_request_id,
            justification=justification,
            awarded_by=authority.account_id,
        )
        authority.audit(
            "academics.researcher.award",
            "academics.researcher_award",
            result["id"],
            reason=AuditReason.APPROVED,
            after=AuditState.ACTIVE,
            academic_scope_id=academic_scope_id,
            related_id=account_id,
        )
        return result


def researcher_awards(session, *, academic_scope_id=None, page, page_size):
    authority = load_authority(session)
    _reach(authority, AWARD)
    return records.list_awards(
        scopes=authority.academic_reach(AWARD),
        academic_scope_id=academic_scope_id,
        page=page,
        page_size=page_size,
    )


def end_researcher_award(session, *, award_id, reason):
    """No exige una cuenta activa: la distinción también se retira a quien ya no participa."""
    _reach(load_authority(session), AWARD)
    before = records.get_award(award_id)
    if before is None:
        raise Problem("NOT_FOUND")
    with transaction.atomic():
        scope_id = before["academic_scope_id"]
        authority = load_authority(
            session, lock=True, accounts=(before["account_id"],), scopes=(scope_id,)
        )
        authority.require(
            Action.RESEARCHER_AWARD,
            ResourceFacts(ResourceKind.RESEARCHER_REQUEST, scope=academic_scope(scope_id)),
        )
        if before["account_id"] == authority.account_id:
            raise Problem("FORBIDDEN")
        result = commands.end_award(
            award_id=award_id, reason=reason, ended_by=authority.account_id, now=authority.now()
        )
        authority.audit(
            "academics.researcher.end",
            "academics.researcher_award",
            award_id,
            reason=AuditReason.REVOKED,
            before=AuditState.ACTIVE,
            after=AuditState.CLOSED,
            academic_scope_id=scope_id,
            related_id=before["account_id"],
        )
        return result
