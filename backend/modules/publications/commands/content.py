"""M06: publicar, sustituir, retirar y destacar dentro del caso coordinado."""

from datetime import time

from django.db import connection

from core.contacts import normalize_contact
from core.problems import Problem
from modules.publications.models import EventDetail, Highlight, Publication
from modules.publications.selectors.highlights import highlight_projection


def _atomic():
    if not connection.in_atomic_block:
        raise RuntimeError("La divulgación requiere la transacción del coordinador.")


def _write_event(row, event):
    if event is None:
        EventDetail.objects.filter(publication=row).delete()
        return
    contact = event["contact"]
    values = {
        "event_date": event["event_date"],
        "start_time": time.fromisoformat(event["start_time"]) if event["start_time"] else None,
        "time_zone": event["time_zone"],
        "mode": event["mode"],
        "venue": event["venue"],
        "participation_url": event["participation_url"],
        "contact_kind": contact["kind"] if contact else None,
        "contact_value": normalize_contact(
            kind=contact["kind"], value=contact["value"], path="event.contact.value"
        )
        if contact
        else None,
    }
    EventDetail.objects.update_or_create(publication=row, defaults=values)


def publish(*, data, owner_account_id, owner_organization_id, author_id, now):
    _atomic()
    row = Publication.objects.create(
        owner_account_id=owner_account_id,
        owner_organization_id=owner_organization_id,
        author_id=author_id,
        kind=data["kind"],
        title=data["title"],
        body=data["body"],
        status="published",
        published_at=now,
    )
    _write_event(row, data["event"])
    return row.pk


def _lock(publication_id, expected_version):
    _atomic()
    row = Publication.objects.select_for_update().get(pk=publication_id)
    if row.row_version != expected_version:
        raise Problem("VERSION_CONFLICT")
    if row.status != "published" or row.visibility == "removed":
        raise Problem("STATE_CONFLICT")
    return row


def replace(*, publication_id, expected_version, data):
    row = _lock(publication_id, expected_version)
    if row.kind != data["kind"]:
        # El detalle referencia (id, kind): se retira antes de cambiar la clase.
        EventDetail.objects.filter(publication=row).delete()
        row.kind = data["kind"]
    row.title, row.body = data["title"], data["body"]
    row.row_version += 1
    row.save()
    _write_event(row, data["event"])
    return row.row_version


def withdraw(*, publication_id, expected_version):
    row = _lock(publication_id, expected_version)
    row.status = "withdrawn"
    row.row_version += 1
    row.save(update_fields=("status", "row_version"))
    return row.row_version


def set_visibility(*, publication_id, visibility):
    _atomic()
    row = Publication.objects.select_for_update().get(pk=publication_id)
    if row.visibility == "removed" and visibility != "removed":
        raise Problem("STATE_CONFLICT")
    row.visibility = visibility
    row.row_version += 1
    row.save(update_fields=("visibility", "row_version"))


def restore_visibility(*, publication_id):
    """Solo desde oculto: ni lo visible ni lo retirado admiten esta transición."""
    _atomic()
    row = Publication.objects.select_for_update().get(pk=publication_id)
    if row.visibility != "hidden":
        raise Problem("STATE_CONFLICT")
    row.visibility = "visible"
    row.row_version += 1
    row.save(update_fields=("visibility", "row_version"))


def create_highlight(*, kind, target_id, granted_by, source_grant_id, ends_at, now):
    """No duplica uno vigente; uno cuyo plazo terminó se cierra al renovarlo."""
    _atomic()
    field = {f"{kind}_id": target_id}
    current = Highlight.objects.select_for_update().filter(**field, revoked_at__isnull=True).first()
    if current is not None:
        if current.ends_at is None or current.ends_at > now:
            raise Problem("STATE_CONFLICT")
        current.revoked_at, current.revoked_by_id = now, granted_by
        current.save(update_fields=("revoked_at", "revoked_by"))
    return highlight_projection(
        Highlight.objects.create(
            **field,
            granted_by_id=granted_by,
            source_grant_id=source_grant_id,
            starts_at=now,
            ends_at=ends_at,
        )
    )


def revoke_highlight(*, highlight_id, revoked_by, now):
    _atomic()
    row = Highlight.objects.select_for_update().filter(pk=highlight_id).first()
    if row is None:
        raise Problem("NOT_FOUND")
    if row.revoked_at is not None:
        raise Problem("STATE_CONFLICT")
    row.revoked_at, row.revoked_by_id = now, revoked_by
    row.save(update_fields=("revoked_at", "revoked_by"))
    return highlight_projection(row)
