"""M01: lecturas privadas; solo application autoriza su entrega a un revisor."""

from django.db import connection
from django.db.models import Value
from django.db.models.functions import Lower

from modules.identity.contracts.recovery import RecoveryFailure, RecoveryPage, RecoveryRecord
from modules.identity.models import Account, RecoveryRequest

FIELDS = (
    "id",
    "claimed_email",
    "account_id",
    "reply_contact",
    "statement",
    "status",
    "decided_by_id",
    "decided_at",
    "decision_reason",
    "created_at",
)


def get_recovery(*, request_id, lock=False):
    rows = RecoveryRequest.objects.filter(pk=request_id)
    if lock:
        if not connection.in_atomic_block:
            raise RuntimeError("El expediente requiere la transacción del coordinador.")
        rows = rows.select_for_update(of=("self",))
    row = rows.values_list(*FIELDS).first()
    if row is None:
        raise RecoveryFailure("NOT_FOUND")
    return RecoveryRecord(*row)


def list_recoveries(*, page, page_size):
    if type(page) is not int or page < 1 or type(page_size) is not int or not 1 <= page_size <= 100:
        raise RecoveryFailure("VALIDATION_ERROR")
    rows = RecoveryRequest.objects.order_by("-created_at", "-pk")
    offset = (page - 1) * page_size
    return RecoveryPage(
        rows.count(),
        page,
        page_size,
        tuple(
            RecoveryRecord(*row) for row in rows.values_list(*FIELDS)[offset : offset + page_size]
        ),
    )


def resolve_claim(*, claimed_email):
    # Solo después de autorizar la consulta privada. No vincula el alta anónima.
    return (
        Account.objects.alias(email_identity=Lower("email"))
        .filter(email_identity=Lower(Value(claimed_email)))
        .values_list("pk", flat=True)
        .first()
    )
