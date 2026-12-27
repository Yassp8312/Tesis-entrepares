"""M05: publicación, edición y vigencia. El coordinador autoriza y retiene las anclas."""

from decimal import Decimal

from django.db import connection

from core.contacts import normalize_contacts
from core.problems import Problem, invalid
from modules.opportunities.models import (
    Funding,
    LifecycleEvent,
    Need,
    Opportunity,
    OpportunityContact,
)


def _atomic():
    if not connection.in_atomic_block:
        raise RuntimeError("La oportunidad requiere la transacción del coordinador.")


def _write_needs(row, needs):
    seen = set()
    for index, item in enumerate(needs):
        key = (item["description"].casefold(), item["discipline_id"])
        if key in seen:
            raise invalid(f"needs[{index}]", "duplicate", "Esta necesidad está repetida.")
        seen.add(key)
    Need.objects.filter(opportunity=row).delete()
    for order, item in enumerate(needs):
        Need.objects.create(opportunity=row, sort_order=order, **item)


def _write_contacts(row, contacts):
    contacts = normalize_contacts(contacts, path="public_contacts")
    OpportunityContact.objects.filter(opportunity=row).delete()
    for order, item in enumerate(contacts):
        OpportunityContact.objects.create(opportunity=row, sort_order=order, **item)


def _write_funding(row, funding, currencies):
    Funding.objects.filter(opportunity=row).delete()
    if funding is None:
        return
    if funding["currency_code"] not in currencies:
        raise invalid("funding.currency_code", "unsupported", "Elige una moneda de la lista.")
    Funding.objects.create(
        opportunity=row, **{**funding, "estimated_amount": Decimal(funding["estimated_amount"])}
    )


def _event(row, *, kind, actor_id, from_state, previous, now):
    LifecycleEvent.objects.create(
        opportunity=row,
        validity_revision=row.validity_revision,
        event_kind=kind,
        actor_id=actor_id,
        from_state=from_state,
        to_state=row.lifecycle,
        previous_expires_at=previous,
        new_expires_at=row.expires_at,
        created_at=now,
    )


def publish(
    *, data, owner_account_id, owner_organization_id, author_id, expires_at, currencies, now
):
    _atomic()
    row = Opportunity.objects.create(
        owner_account_id=owner_account_id,
        owner_organization_id=owner_organization_id,
        author_id=author_id,
        title=data["title"],
        description=data["description"],
        area=data["area"],
        responsible_label=data["responsible_label"],
        lifecycle="active",
        published_at=now,
        expires_at=expires_at,
        validity_revision=1,
    )
    _write_needs(row, data["needs"])
    _write_contacts(row, data["public_contacts"])
    _write_funding(row, data["funding"], currencies)
    _event(row, kind="publish", actor_id=author_id, from_state="draft", previous=None, now=now)
    return row.pk


def lock_version(*, opportunity_id, expected_version):
    _atomic()
    row = Opportunity.objects.select_for_update().get(pk=opportunity_id)
    if row.row_version != expected_version:
        raise Problem("VERSION_CONFLICT")
    if row.visibility == "removed":
        raise Problem("STATE_CONFLICT")
    return row


def update(*, opportunity_id, expected_version, changes, currencies):
    row = lock_version(opportunity_id=opportunity_id, expected_version=expected_version)
    for name in ("title", "description", "area", "responsible_label"):
        if name in changes:
            setattr(row, name, changes[name])
    if "needs" in changes:
        _write_needs(row, changes["needs"])
    if "public_contacts" in changes:
        _write_contacts(row, changes["public_contacts"])
    if "funding" in changes:
        _write_funding(row, changes["funding"], currencies)
    row.row_version += 1
    row.save()
    return row.row_version


def _advance(row, *, kind, state, expires_at, actor_id, now):
    before, previous = row.lifecycle, row.expires_at
    row.lifecycle, row.expires_at = state, expires_at
    row.validity_revision += 1
    row.row_version += 1
    row.save()
    _event(row, kind=kind, actor_id=actor_id, from_state=before, previous=previous, now=now)
    return row.validity_revision


def _expire(row, now):
    return _advance(
        row, kind="expire", state="expired", expires_at=row.expires_at, actor_id=None, now=now
    )


def transition(*, opportunity_id, expected_version, action, expires_at, actor_id, now):
    """close, extend o reactivate. Un vencimiento pendiente se registra antes de seguir."""
    row = lock_version(opportunity_id=opportunity_id, expected_version=expected_version)
    overdue = row.lifecycle == "active" and row.expires_at <= now
    active = row.lifecycle == "active" and not overdue
    if (action == "reactivate") is active or row.lifecycle == "draft":
        raise Problem("STATE_CONFLICT")
    # Extender o reactivar no elude una ocultación decidida por moderación.
    if action != "close" and row.visibility != "visible":
        raise Problem("STATE_CONFLICT")
    if overdue:
        _expire(row, now)
    return _advance(
        row,
        kind=action,
        state="closed" if action == "close" else "active",
        expires_at=row.expires_at if action == "close" else expires_at,
        actor_id=actor_id,
        now=now,
    )


def expire(*, opportunity_id, now):
    """SYS01: repetible; omite una fila ocupada o renovada mientras esperaba."""
    _atomic()
    row = (
        Opportunity.objects.select_for_update(skip_locked=True)
        .filter(pk=opportunity_id, lifecycle="active", expires_at__lte=now)
        .first()
    )
    return _expire(row, now) if row else None


def set_visibility(*, opportunity_id, visibility):
    """Solo moderación, a través de application; conserva vigencia e historial."""
    _atomic()
    row = Opportunity.objects.select_for_update().get(pk=opportunity_id)
    if row.visibility == "removed" and visibility != "removed":
        raise Problem("STATE_CONFLICT")
    row.visibility = visibility
    row.row_version += 1
    row.save(update_fields=("visibility", "row_version"))


def restore_visibility(*, opportunity_id):
    """Solo desde oculto: ni lo visible ni lo retirado admiten esta transición."""
    _atomic()
    row = Opportunity.objects.select_for_update().get(pk=opportunity_id)
    if row.visibility != "hidden":
        raise Problem("STATE_CONFLICT")
    row.visibility = "visible"
    row.row_version += 1
    row.save(update_fields=("visibility", "row_version"))
