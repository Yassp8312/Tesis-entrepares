"""SP12 y SP13: novedades, eventos y selección de contenido destacado."""

from datetime import timedelta

from django.db import transaction

from application.authority import load_authority
from application.content import content_authority, ensure_owner, project
from core.paging import Page
from core.problems import Problem, invalid
from modules.access.contracts import Action, ResourceFacts, ResourceKind
from modules.audit.contracts import AuditReason, AuditState
from modules.opportunities.selectors import content as opportunity_content
from modules.publications.commands import content as commands
from modules.publications.selectors import content
from modules.publications.selectors import highlights as highlight_selectors

KIND = ResourceKind.PUBLICATION
RESOURCE = "publications.publication"


def _projected(rows, now, *, managed):
    return project(
        rows,
        managed=managed,
        highlighted=highlight_selectors.highlighted("publication", [r["id"] for r in rows], now),
    )


def _page(page, now, *, managed):
    return Page(
        page.count, page.page, page.page_size, _projected(page.results, now, managed=managed)
    )


def _managed(publication_id, now):
    return _projected([content.get_managed(publication_id)], now, managed=True)[0]


def search(session, **filters):
    now = session.operation.now()
    return _page(content.list_public(now=now, **filters), now, managed=False)


def public_detail(session, *, publication_id):
    now = session.operation.now()
    row = content.get_public(publication_id, now=now)
    if row is None:
        raise Problem("NOT_FOUND")
    return _projected([row], now, managed=False)[0]


def managed_list(session, *, organization_id=None, page, page_size):
    authority = content_authority(
        session, Action.PUBLICATION_MANAGE_READ, KIND, organization_id=organization_id
    )
    return _page(
        content.list_managed(
            account_id=authority.account_id,
            organization_id=organization_id,
            page=page,
            page_size=page_size,
        ),
        authority.now(),
        managed=True,
    )


def _open(session, action, publication_id, organization_id, *, lock=False):
    authority = content_authority(session, action, KIND, organization_id=organization_id, lock=lock)
    ensure_owner(content.get_responsibles(publication_id), authority, organization_id)
    return authority


def managed_detail(session, *, publication_id, organization_id=None):
    authority = _open(session, Action.PUBLICATION_MANAGE_READ, publication_id, organization_id)
    return _managed(publication_id, authority.now())


def publish(session, *, organization_id=None, **data):
    with transaction.atomic():
        authority = content_authority(
            session, Action.PUBLICATION_PUBLISH, KIND, organization_id=organization_id, lock=True
        )
        now = authority.now()
        publication_id = commands.publish(
            data=data,
            owner_account_id=None if organization_id else authority.account_id,
            owner_organization_id=organization_id,
            author_id=authority.account_id,
            now=now,
        )
        authority.audit(
            Action.PUBLICATION_PUBLISH.value,
            RESOURCE,
            publication_id,
            reason=AuditReason.CREATED,
            before=AuditState.DRAFT,
            after=AuditState.PUBLISHED,
            organization_id=organization_id,
        )
        return _managed(publication_id, now)


def replace(session, *, publication_id, expected_version, organization_id=None, **data):
    with transaction.atomic():
        authority = _open(
            session, Action.PUBLICATION_MUTATE, publication_id, organization_id, lock=True
        )
        version = commands.replace(
            publication_id=publication_id, expected_version=expected_version, data=data
        )
        authority.audit(
            "publications.update",
            RESOURCE,
            publication_id,
            reason=AuditReason.UPDATED,
            organization_id=organization_id,
            revision=version,
        )
        return _managed(publication_id, authority.now())


def withdraw(session, *, publication_id, expected_version, organization_id=None):
    with transaction.atomic():
        authority = _open(
            session, Action.PUBLICATION_MUTATE, publication_id, organization_id, lock=True
        )
        version = commands.withdraw(
            publication_id=publication_id, expected_version=expected_version
        )
        authority.audit(
            "publications.withdraw",
            RESOURCE,
            publication_id,
            reason=AuditReason.CANCELLED,
            before=AuditState.PUBLISHED,
            after=AuditState.WITHDRAWN,
            organization_id=organization_id,
            revision=version,
        )
        return _managed(publication_id, authority.now())


# Destacados -----------------------------------------------------------------------


def _editor(session, kind=ResourceKind.PUBLICATION, *, lock=False):
    authority = load_authority(session, lock=lock)
    authority.require(Action.HIGHLIGHT_CREATE, ResourceFacts(kind))
    return authority


def highlights(session, *, page, page_size):
    _editor(session)
    return highlight_selectors.list_highlights(page=page, page_size=page_size)


def highlight(session, *, target):
    kind, target_id = target["kind"], target["id"]
    with transaction.atomic():
        authority = _editor(session, ResourceKind(kind), lock=True)
        now = authority.now()
        source = opportunity_content if kind == "opportunity" else content
        if source.get_public(target_id, now=now) is None:
            raise invalid("target.id", "not_public", "El contenido no está publicado.")
        result = commands.create_highlight(
            kind=kind,
            target_id=target_id,
            granted_by=authority.account_id,
            source_grant_id=authority.live_grants("publications.highlight")[0].id,
            ends_at=now + timedelta(days=session.policy.highlight_days),
            now=now,
        )
        authority.audit(
            "publications.highlight",
            "publications.highlight",
            result["id"],
            reason=AuditReason.CREATED,
            after=AuditState.ACTIVE,
            related_id=target_id,
        )
        return result


def revoke_highlight(session, *, highlight_id, reason):
    """El motivo se exige por contrato; el registro conserva fecha, actor y código técnico."""
    with transaction.atomic():
        authority = _editor(session, lock=True)
        result = commands.revoke_highlight(
            highlight_id=highlight_id, revoked_by=authority.account_id, now=authority.now()
        )
        authority.audit(
            "publications.highlight.revoke",
            "publications.highlight",
            highlight_id,
            reason=AuditReason.REVOKED,
            before=AuditState.ACTIVE,
            after=AuditState.CLOSED,
        )
        return result
