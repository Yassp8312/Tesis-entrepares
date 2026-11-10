"""Proyección privada M01, llamada con el ancla de cuenta ya bloqueada."""

from django.db import connection

from modules.identity.contracts.confirmation import ConfirmationData
from modules.identity.models import EmailChallenge

FIELDS = (
    "id",
    "account_id",
    "purpose",
    "key_version",
    "created_at",
    "expires_at",
    "consumed_at",
    "invalidated_at",
    "email_snapshot",
)


def lock_confirmation_data(*, challenge_id, account_id):
    if not connection.in_atomic_block:
        raise RuntimeError("La comprobación requiere transacción del coordinador.")
    row = (
        EmailChallenge.objects.filter(pk=challenge_id, account_id=account_id)
        .select_for_update()
        .values_list(*FIELDS)
        .first()
    )
    return ConfirmationData(*row) if row else None
