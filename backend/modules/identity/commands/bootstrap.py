"""M01 comprueba al operador sin iniciar sesión ni atribuirle permisos."""

from django.db import connection

from modules.identity.models import Account


def authenticate_bootstrap_operator(*, account_id, password):
    if not connection.in_atomic_block:
        raise RuntimeError("La autenticación del operador requiere transacción explícita.")
    if type(password) is not str or not password.strip() or len(password) > 128:
        return False
    account = Account.objects.filter(pk=account_id, is_active=True).first()
    return account is not None and account.check_password(password)
