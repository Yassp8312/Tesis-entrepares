"""M09: aviso por revisión de vigencia e intenciones por destinatario."""

from django.db import connection

from modules.notifications.contracts import EXPIRY_REMINDER_TEMPLATE
from modules.notifications.models import Notice, OutboxMessage


def _atomic():
    if not connection.in_atomic_block:
        raise RuntimeError("Los avisos requieren la transacción del coordinador.")


def schedule_reminder(*, opportunity_id, validity_revision, scheduled_for):
    _atomic()
    return Notice.objects.create(
        opportunity_id=opportunity_id,
        validity_revision=validity_revision,
        scheduled_for=scheduled_for,
        channel="email",
    ).pk


def cancel_reminders(*, opportunity_id, now, reason):
    """Anula el aviso y las salidas aún no emitidas de revisiones anteriores."""
    _atomic()
    ids = tuple(
        Notice.objects.select_for_update()
        .filter(opportunity_id=opportunity_id, cancelled_at__isnull=True)
        .order_by("pk")
        .values_list("pk", flat=True)
    )
    Notice.objects.filter(pk__in=ids).update(
        cancelled_at=now, cancellation_reason=reason, updated_at=now
    )
    OutboxMessage.objects.filter(notice_id__in=ids, status__in=("pending", "failed")).update(
        status="cancelled", updated_at=now
    )
    return ids


def enqueue_reminder(*, notice, recipients, now):
    """Una intención por aviso y persona; repetir el ejecutor no la duplica."""
    _atomic()
    created = 0
    for account_id, email in recipients:
        _, new = OutboxMessage.objects.get_or_create(
            idempotency_key=f"{EXPIRY_REMINDER_TEMPLATE}:{notice.notice_id}:{account_id}",
            defaults={
                "notice_id": notice.notice_id,
                "recipient_account_id": account_id,
                "channel": "email",
                "destination": email,
                "template_key": EXPIRY_REMINDER_TEMPLATE,
                "payload": {
                    "notice_id": str(notice.notice_id),
                    "opportunity_id": str(notice.opportunity_id),
                    "validity_revision": notice.validity_revision,
                },
                "available_at": now,
            },
        )
        created += new
    return created
