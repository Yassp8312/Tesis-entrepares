"""SP09–SP11: oportunidades personales y de entidades, vigencia, avisos y ejecución."""

from django.db import transaction

from application.content import content_authority, ensure_owner, project
from core.calendar import expiry_after_months, local_days_before
from core.paging import Page
from core.problems import Problem, invalid
from modules.academics.selectors.catalog import describe_disciplines
from modules.access.contracts import Action, ResourceKind
from modules.audit.commands import append_event
from modules.audit.contracts import (
    ActorKind,
    AuditEntry,
    AuditProjection,
    AuditReason,
    AuditState,
    ContextKind,
)
from modules.identity.selectors import lock_account_states
from modules.notifications.commands import notices as notice_commands
from modules.notifications.selectors.delivery import get_notice_opportunity, lock_notice
from modules.notifications.selectors.notices import list_due_notices
from modules.opportunities.commands import content as commands
from modules.opportunities.selectors import content
from modules.opportunities.selectors.delivery import get_delivery_owner, lock_delivery_opportunity
from modules.organizations.selectors.records import current_representatives
from modules.publications.selectors.highlights import highlighted

KIND = ResourceKind.OPPORTUNITY
RESOURCE = "opportunities.opportunity"
TRANSITIONS = {
    "close": (Action.OPPORTUNITY_CLOSE, AuditReason.CLOSED, AuditState.CLOSED),
    "extend": (Action.OPPORTUNITY_EXTEND, AuditReason.EXTENDED, AuditState.ACTIVE),
    "reactivate": (Action.OPPORTUNITY_REACTIVATE, AuditReason.REACTIVATED, AuditState.ACTIVE),
}


def _projected(rows, now, *, managed):
    return project(
        rows,
        managed=managed,
        highlighted=highlighted("opportunity", [row["id"] for row in rows], now),
    )


def _page(page, now, *, managed):
    return Page(
        page.count, page.page, page.page_size, _projected(page.results, now, managed=managed)
    )


def _managed(opportunity_id, now):
    return _projected([content.get_managed(opportunity_id, now=now)], now, managed=True)[0]


# Consulta pública ----------------------------------------------------------------


def search(session, *, ordering=None, **filters):
    now = session.operation.now()
    return _page(content.list_public(now=now, **filters), now, managed=False)


def public_detail(session, *, opportunity_id):
    now = session.operation.now()
    row = content.get_public(opportunity_id, now=now)
    if row is None:
        raise Problem("NOT_FOUND")
    return _projected([row], now, managed=False)[0]


# Gestión --------------------------------------------------------------------------


def managed_list(session, *, organization_id=None, page, page_size):
    authority = content_authority(
        session, Action.OPPORTUNITY_MANAGE_READ, KIND, organization_id=organization_id
    )
    now = authority.now()
    return _page(
        content.list_managed(
            account_id=authority.account_id,
            organization_id=organization_id,
            now=now,
            page=page,
            page_size=page_size,
        ),
        now,
        managed=True,
    )


def _open(session, action, opportunity_id, organization_id, *, lock=False):
    authority = content_authority(session, action, KIND, organization_id=organization_id, lock=lock)
    ensure_owner(content.get_responsibles(opportunity_id), authority, organization_id)
    return authority


def managed_detail(session, *, opportunity_id, organization_id=None):
    authority = _open(session, Action.OPPORTUNITY_MANAGE_READ, opportunity_id, organization_id)
    return _managed(opportunity_id, authority.now())


def history(session, *, opportunity_id, organization_id=None, page, page_size):
    _open(session, Action.OPPORTUNITY_MANAGE_READ, opportunity_id, organization_id)
    return content.list_history(opportunity_id=opportunity_id, page=page, page_size=page_size)


def _check_disciplines(needs):
    known = describe_disciplines(row["discipline_id"] for row in needs if row["discipline_id"])
    for index, row in enumerate(needs):
        if row["discipline_id"] and row["discipline_id"] not in known:
            raise invalid(
                f"needs[{index}].discipline_id", "not_found", "Elige una entrada del catálogo."
            )


def _schedule(policy, *, opportunity_id, revision, expires_at, now):
    """Un plazo menor que la antelación acordada no genera un aviso tardío."""
    moment = local_days_before(instant=expires_at, days=policy.reminder_days, zone=policy.time_zone)
    if moment > now:
        notice_commands.schedule_reminder(
            opportunity_id=opportunity_id, validity_revision=revision, scheduled_for=moment
        )


def publish(session, *, organization_id=None, **data):
    policy = session.policy
    with transaction.atomic():
        authority = content_authority(
            session, Action.OPPORTUNITY_PUBLISH, KIND, organization_id=organization_id, lock=True
        )
        _check_disciplines(data["needs"])
        now = authority.now()
        expires_at = expiry_after_months(
            now=now, months=policy.validity_months, zone=policy.time_zone
        )
        opportunity_id = commands.publish(
            data=data,
            owner_account_id=None if organization_id else authority.account_id,
            owner_organization_id=organization_id,
            author_id=authority.account_id,
            expires_at=expires_at,
            currencies=policy.currencies,
            now=now,
        )
        _schedule(policy, opportunity_id=opportunity_id, revision=1, expires_at=expires_at, now=now)
        authority.audit(
            Action.OPPORTUNITY_PUBLISH.value,
            RESOURCE,
            opportunity_id,
            reason=AuditReason.CREATED,
            before=AuditState.DRAFT,
            after=AuditState.ACTIVE,
            organization_id=organization_id,
            revision=1,
        )
        return _managed(opportunity_id, now)


def edit(session, *, opportunity_id, expected_version, organization_id=None, **changes):
    if not changes:
        raise invalid("$", "empty", "Indica al menos un dato que quieras cambiar.")
    with transaction.atomic():
        authority = _open(
            session, Action.OPPORTUNITY_UPDATE, opportunity_id, organization_id, lock=True
        )
        _check_disciplines(changes.get("needs", ()))
        version = commands.update(
            opportunity_id=opportunity_id,
            expected_version=expected_version,
            changes=changes,
            currencies=session.policy.currencies,
        )
        authority.audit(
            Action.OPPORTUNITY_UPDATE.value,
            RESOURCE,
            opportunity_id,
            reason=AuditReason.UPDATED,
            organization_id=organization_id,
            revision=version,
        )
        return _managed(opportunity_id, authority.now())


def change_validity(session, *, action, opportunity_id, expected_version, organization_id=None):
    permission, reason, state = TRANSITIONS[action]
    policy = session.policy
    with transaction.atomic():
        authority = _open(session, permission, opportunity_id, organization_id, lock=True)
        now = authority.now()
        expires_at = expiry_after_months(
            now=now, months=policy.validity_months, zone=policy.time_zone
        )
        revision = commands.transition(
            opportunity_id=opportunity_id,
            expected_version=expected_version,
            action=action,
            expires_at=expires_at,
            actor_id=authority.account_id,
            now=now,
        )
        notice_commands.cancel_reminders(
            opportunity_id=opportunity_id, now=now, reason=reason.value
        )
        if action != "close":
            _schedule(
                policy,
                opportunity_id=opportunity_id,
                revision=revision,
                expires_at=expires_at,
                now=now,
            )
        authority.audit(
            permission.value,
            RESOURCE,
            opportunity_id,
            reason=reason,
            after=state,
            organization_id=organization_id,
            revision=revision,
        )
        return _managed(opportunity_id, now)


# Ejecución programada (SYS01 y preparación de SYS02) ----------------------------------


def expire_due(operation, *, limit=500):
    """Cada oportunidad se resuelve en su transacción; un fallo no pierde las demás."""
    expired = 0
    for opportunity_id in content.list_overdue(now=operation.now(), limit=limit):
        with transaction.atomic():
            now = operation.now()
            revision = commands.expire(opportunity_id=opportunity_id, now=now)
            if revision is None:
                continue
            notice_commands.cancel_reminders(
                opportunity_id=opportunity_id, now=now, reason=AuditReason.EXPIRED.value
            )
            append_event(
                entry=AuditEntry(
                    ActorKind.SYSTEM,
                    ContextKind.SYSTEM,
                    "opportunities.expire",
                    RESOURCE,
                    opportunity_id,
                    reason=AuditReason.EXPIRED,
                    before_state=AuditProjection(status=AuditState.ACTIVE),
                    after_state=AuditProjection(status=AuditState.EXPIRED, revision=revision),
                ),
                operation=operation,
            )
            expired += 1
    return expired


def prepare_due_notices(operation, *, limit=500):
    """Convierte avisos vigentes en intenciones para el titular o cada representante."""
    prepared = 0
    for notice_id in list_due_notices(now=operation.now(), limit=limit):
        with transaction.atomic():
            opportunity_id = get_notice_opportunity(notice_id=notice_id)
            owner_account, owner_organization = get_delivery_owner(opportunity_id=opportunity_id)
            recipients = (
                current_representatives(owner_organization)
                if owner_organization
                else (owner_account,)
            )
            accounts = lock_account_states(account_ids=tuple(recipients)) if recipients else ()
            opportunity = lock_delivery_opportunity(opportunity_id=opportunity_id)
            notice = lock_notice(notice_id=notice_id)
            now = operation.now()
            if (
                notice.cancelled_at is not None
                or notice.validity_revision != opportunity.validity_revision
                or opportunity.lifecycle != "active"
                or opportunity.visibility != "visible"
                or opportunity.expires_at <= now
                or not accounts
            ):
                # Un aviso que perdió su motivo se cierra; no se reintenta en cada ejecución.
                notice_commands.cancel_reminders(
                    opportunity_id=opportunity_id, now=now, reason=AuditReason.CANCELLED.value
                )
                continue
            prepared += notice_commands.enqueue_reminder(
                notice=notice,
                recipients=[(row.account_id, row.email) for row in accounts if row.is_active],
                now=now,
            )
    return prepared
