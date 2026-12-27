"""SP14 y SP15: reportes, decisiones, medidas, revisión e historial autorizado."""

from dataclasses import replace

from django.db import transaction

from application.authority import load_authority
from application.policy import RESTRICTABLE
from core.problems import Problem, invalid
from modules.access.commands.grants import ensure_restrictable
from modules.access.contracts import Action, ResourceFacts, ResourceKind
from modules.audit.contracts import AuditReason, AuditState
from modules.audit.selectors import events
from modules.moderation.commands import records as commands
from modules.moderation.selectors import records
from modules.opportunities.commands import content as opportunity_commands
from modules.opportunities.selectors import content as opportunity_content
from modules.publications.commands import content as publication_commands
from modules.publications.selectors import content as publication_content


def _source(kind):
    return opportunity_content if kind == "opportunity" else publication_content


def report(session, *, target, reason):
    kind, target_id = target["kind"], target["id"]
    with transaction.atomic():
        authority = load_authority(session, lock=True)
        authority.require(Action.REPORT_CREATE, ResourceFacts(ResourceKind(kind), id=target_id))
        source = _source(kind)
        if source.get_public(target_id, now=authority.now()) is None:
            raise invalid("target.id", "not_public", "El contenido no está publicado.")
        if authority.account_id == source.get_responsibles(target_id)["owner_account_id"]:
            raise Problem("STATE_CONFLICT")
        result = commands.create_report(
            kind=kind, target_id=target_id, reported_by=authority.account_id, reason=reason
        )
        authority.audit(
            "moderation.report",
            "moderation.report",
            result["id"],
            reason=AuditReason.CREATED,
            after=AuditState.PENDING,
            related_id=target_id,
        )
        return result


def own_reports(session, *, page, page_size):
    authority = load_authority(session)
    return records.own_reports(account_id=authority.account_id, page=page, page_size=page_size)


def _moderator(session, kind=ResourceKind.REPORT, *, lock=False, accounts=()):
    authority = load_authority(session, lock=lock, accounts=accounts)
    authority.require(Action.MODERATION_REVIEW, ResourceFacts(kind))
    return authority


def report_queue(session, *, page, page_size):
    _moderator(session)
    return records.open_reports(page=page, page_size=page_size)


def report_detail(session, *, report_id):
    _moderator(session)
    row = records.get_report(report_id)
    if row is None:
        raise Problem("NOT_FOUND")
    return row


def _check_measure(authority, data, *, path):
    if data["account_id"] == authority.account_id:
        raise Problem("FORBIDDEN")
    if data["kind"] == "ban":
        # Exige alcance definido y vía de revisión operativa antes de bloquear.
        authority.require(Action.BAN_APPLY, ResourceFacts(ResourceKind.REPORT))
        for index, item in enumerate(data["restrictions"]):
            if item["capability_code"] not in RESTRICTABLE:
                raise invalid(
                    f"{path}.restrictions[{index}].capability_code",
                    "not_restrictable",
                    "Esta acción no se puede restringir.",
                )


def _apply_measure(authority, *, decision_id, data, path):
    if data["kind"] == "ban":
        ensure_restrictable(item["capability_code"] for item in data["restrictions"])
    measure = commands.create_measure(
        decision_id=decision_id, data=data, now=authority.now(), path=path
    )
    authority.audit(
        "moderation.measure.create",
        "moderation.measure",
        measure["id"],
        reason=AuditReason.CREATED,
        after=AuditState.ACTIVE,
        related_id=data["account_id"],
    )
    return measure


def decide_report(session, *, report_id, outcome, reason, content_action, measures):
    """La decisión, la visibilidad y las medidas se confirman o revierten juntas."""
    before = report_detail(session, report_id=report_id)
    kind = "opportunity" if before["opportunity_id"] else "publication"
    target_id = before["opportunity_id"] or before["publication_id"]
    responsible = _source(kind).get_responsibles(target_id)
    affected = {row["account_id"] for row in measures}
    # Solo responden la persona titular o quien publicó materialmente el contenido.
    accountable = {responsible["owner_account_id"], responsible["author_id"]} - {None}
    if len(affected) != len(measures) or affected - accountable:
        raise invalid(
            "measures",
            "not_responsible",
            "La medida debe dirigirse a quien responde del contenido.",
        )
    with transaction.atomic():
        authority = _moderator(session, lock=True, accounts=tuple(accountable))
        if authority.account_id in accountable:
            raise Problem("FORBIDDEN")
        for index, data in enumerate(measures):
            _check_measure(authority, data, path=f"measures[{index}]")
        result = commands.decide_report(
            report_id=report_id,
            decided_by=authority.account_id,
            outcome=outcome,
            reason=reason,
            content_action=content_action,
        )
        if content_action != "none":
            visibility = "hidden" if content_action == "hide" else "removed"
            if kind == "opportunity":
                opportunity_commands.set_visibility(opportunity_id=target_id, visibility=visibility)
            else:
                publication_commands.set_visibility(publication_id=target_id, visibility=visibility)
        for index, data in enumerate(measures):
            _apply_measure(
                authority, decision_id=result["id"], data=data, path=f"measures[{index}]"
            )
        authority.audit(
            "moderation.decide",
            "moderation.report",
            report_id,
            reason=AuditReason.APPROVED if outcome == "violation" else AuditReason.REJECTED,
            before=AuditState.PENDING,
            after=AuditState.CLOSED,
            related_id=target_id,
        )
        return result


def hidden_content(session, *, kind="opportunity", page, page_size):
    _moderator(session)
    result = _source(kind).list_hidden(page=page, page_size=page_size)
    decisions = records.hiding_decisions(
        kind=kind, target_ids=[row["id"] for row in result.results]
    )
    return replace(
        result,
        results=tuple(
            {
                "kind": kind,
                **row,
                "hidden_at": decisions[row["id"]]["created_at"],
                "reason": decisions[row["id"]]["reason"],
            }
            for row in result.results
        ),
    )


def restore_content(session, *, target, reason):
    """Corrige una ocultación; no toca la vigencia ni las medidas, que tienen su propia vía."""
    kind, target_id = target["kind"], target["id"]
    _moderator(session)
    responsible = _source(kind).get_responsibles(target_id)
    if responsible is None:
        raise invalid("target.id", "not_found", "El contenido no existe.")
    accountable = {responsible["owner_account_id"], responsible["author_id"]} - {None}
    with transaction.atomic():
        authority = _moderator(session, lock=True, accounts=tuple(accountable))
        if authority.account_id in accountable:
            raise Problem("FORBIDDEN")
        if kind == "opportunity":
            opportunity_commands.restore_visibility(opportunity_id=target_id)
        else:
            publication_commands.restore_visibility(publication_id=target_id)
        hiding = records.hiding_decisions(kind=kind, target_ids=[target_id])[target_id]
        commands.note_restoration(decision_id=hiding["id"], reason=reason)
        authority.audit(
            "moderation.restore",
            "moderation.report",
            hiding["report_id"],
            reason=AuditReason.REACTIVATED,
            before=AuditState.CLOSED,
            after=AuditState.ACTIVE,
            related_id=target_id,
        )
        return {"kind": kind, "id": target_id, "visibility": "visible"}


# Persona afectada -----------------------------------------------------------------


def own_measures(session, *, page, page_size):
    authority = load_authority(session)
    return records.own_measures(account_id=authority.account_id, page=page, page_size=page_size)


def _own_measure(session, measure_id, action, *, lock=False):
    authority = load_authority(session, lock=lock)
    row = records.get_measure(measure_id)
    authority.require(
        action,
        ResourceFacts(
            ResourceKind.MEASURE,
            id=measure_id,
            affected_account_id=row["account_id"] if row else None,
        ),
    )
    return authority, row


def own_measure(session, *, measure_id):
    return _own_measure(session, measure_id, Action.MEASURE_SELF_READ)[1]


def request_review(session, *, measure_id, reason):
    """Disponible aun con bloqueo vigente; solicitar no suspende la medida."""
    with transaction.atomic():
        authority, _ = _own_measure(session, measure_id, Action.MEASURE_REVIEW_REQUEST, lock=True)
        result = commands.request_review(
            measure_id=measure_id,
            account_id=authority.account_id,
            reason=reason,
            now=authority.now(),
        )
        authority.audit(
            "moderation.review.request",
            "moderation.review_request",
            result["id"],
            reason=AuditReason.CREATED,
            after=AuditState.PENDING,
            related_id=measure_id,
        )
        return result


def own_reviews(session, *, page, page_size):
    authority = load_authority(session)
    return records.own_reviews(account_id=authority.account_id, page=page, page_size=page_size)


def review_queue(session, *, page, page_size):
    _moderator(session, ResourceKind.REVIEW_REQUEST)
    return records.list_reviews(page=page, page_size=page_size)


def review_detail(session, *, request_id):
    _moderator(session, ResourceKind.REVIEW_REQUEST)
    row = records.get_review(request_id)
    if row is None:
        raise Problem("NOT_FOUND")
    return row


def decide_review(session, *, request_id, outcome, reason, replacement):
    """Mantener, revocar o sustituir; la medida original siempre conserva su historial."""
    before = review_detail(session, request_id=request_id)
    affected = before["requested_by"]
    if replacement is not None and replacement["account_id"] != affected:
        raise invalid(
            "replacement.account_id", "mismatch", "La sustitución debe afectar a la misma persona."
        )
    with transaction.atomic():
        authority = _moderator(
            session, ResourceKind.REVIEW_REQUEST, lock=True, accounts=(affected,)
        )
        if affected == authority.account_id:
            raise Problem("FORBIDDEN")
        measure = records.get_measure(before["measure_id"])
        replacement_id = None
        if outcome != "upheld":
            commands.revoke_measure(
                measure_id=measure["id"], revoked_by=authority.account_id, now=authority.now()
            )
        if replacement is not None:
            _check_measure(authority, replacement, path="replacement")
            replacement_id = _apply_measure(
                authority,
                decision_id=measure["source_decision_id"],
                data=replacement,
                path="replacement",
            )["id"]
        result = commands.decide_review(
            request_id=request_id,
            decided_by=authority.account_id,
            outcome=outcome,
            reason=reason,
            replacement_measure_id=replacement_id,
        )
        authority.audit(
            "moderation.review.decide",
            "moderation.review_request",
            request_id,
            reason=AuditReason.REJECTED if outcome == "upheld" else AuditReason.REVOKED,
            before=AuditState.PENDING,
            after=AuditState.CLOSED,
            related_id=measure["id"],
        )
        return result


# Historial ------------------------------------------------------------------------


def _auditor(session):
    authority = load_authority(session)
    types = authority.facts.allowed_audit_types
    if not authority.live_grants("audit.read") or not types:
        raise Problem("FORBIDDEN")
    return {"types": types, "scopes": authority.academic_reach("audit.read")}


def audit_events(session, *, page, page_size, **filters):
    return events.list_events(**_auditor(session), page=page, page_size=page_size, **filters)


def audit_event(session, *, audit_event_id):
    row = events.get_event(audit_event_id, **_auditor(session))
    if row is None:
        raise Problem("NOT_FOUND")
    return row
