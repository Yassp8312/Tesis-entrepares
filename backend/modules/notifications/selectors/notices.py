"""M09: avisos vencidos de fecha que todavía no tienen una intención de envío."""

from modules.notifications.models import Notice


def list_due_notices(*, now, limit):
    return tuple(
        Notice.objects.filter(
            cancelled_at__isnull=True, scheduled_for__lte=now, outbox_messages__isnull=True
        )
        .order_by("scheduled_for", "pk")
        .values_list("pk", flat=True)[:limit]
    )
