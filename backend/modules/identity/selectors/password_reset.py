"""M01: proyección privada para firma, solo bajo ancla de cuenta."""

from django.db import connection

from modules.identity.contracts.password_reset import ResetCredentials
from modules.identity.models import Account


def lock_reset_credentials(*, account_id):
    if not connection.in_atomic_block:
        raise RuntimeError("La lectura de credenciales requiere transacción del coordinador.")
    row = (
        Account.objects.filter(pk=account_id, is_active=True)
        .select_for_update()
        .values_list("id", "email", "password", "last_login")
        .first()
    )
    return ResetCredentials(*row) if row else None
