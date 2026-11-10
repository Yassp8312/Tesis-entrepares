"""M01 persiste la cuenta y los metadatos; no envía, autentica o verifica."""

from datetime import timedelta
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction

from core.correlation import OperationContext
from modules.identity.contracts import ConfirmationState
from modules.identity.contracts.registration import (
    EmailConfirmationPolicy,
    NewRegistrationAccount,
    RegistrationInputError,
    RegistrationIssue,
)
from modules.identity.models import Account, EmailChallenge
from modules.identity.selectors import lock_account_states

PASSWORD_CODES = frozenset(
    {
        "password_too_short",
        "password_too_similar",
        "password_too_common",
        "password_entirely_numeric",
    }
)


def _atomic():
    if not connection.in_atomic_block:
        raise RuntimeError("El alta requiere la transacción del coordinador.")


def _invalid(field, code):
    raise RegistrationInputError((RegistrationIssue(field, code),)) from None


def create_registration_account(*, email: str, password: str) -> NewRegistrationAccount | None:
    """Solo uq_t01_01 se interpreta como cuenta existente; no lee o cambia esa cuenta.

    Valida y deriva el hash también para el duplicado, sin consultar primero su
    existencia. El savepoint conserva utilizable la transacción del coordinador.
    """
    _atomic()
    if type(email) is not str:
        _invalid("email", "invalid")
    email = email.strip()
    if not email:
        _invalid("email", "blank")
    if len(email) > 254:
        _invalid("email", "max_length")
    try:
        email = Account._meta.get_field("email").clean(email, None)
    except ValidationError:
        _invalid("email", "invalid")
    if type(password) is not str:
        _invalid("password", "invalid")
    if not password.strip():
        _invalid("password", "blank")
    if len(password) > 128:
        _invalid("password", "max_length")
    try:
        with transaction.atomic():
            account = Account.objects.create_user(email=email, password=password)
    except ValidationError as error:
        # Solo códigos, nunca mensajes/params de validadores que pudieran contener
        # la contraseña, la dirección o información privada de una extensión.
        codes = tuple(
            dict.fromkeys(
                item.code if item.code in PASSWORD_CODES else "password_policy"
                for item in error.error_list
            )
        )
        raise RegistrationInputError(
            tuple(RegistrationIssue("password", code) for code in codes)
        ) from None
    except IntegrityError as error:
        cause = error.__cause__
        if (
            getattr(cause, "sqlstate", None) == "23505"
            and getattr(getattr(cause, "diag", None), "constraint_name", None) == "uq_t01_01"
        ):
            return None
        raise
    return NewRegistrationAccount(account.pk, account.email)


def create_initial_confirmation(
    *, account_id: UUID, policy: EmailConfirmationPolicy, operation: OperationContext
) -> ConfirmationState:
    _atomic()
    if (
        not isinstance(account_id, UUID)
        or type(policy) is not EmailConfirmationPolicy
        or not isinstance(operation, OperationContext)
    ):
        raise TypeError("La confirmación requiere referencias y configuración internas.")
    policy.__post_init__()
    accounts = lock_account_states(account_ids=(account_id,))
    if not accounts or not accounts[0].is_active:
        raise ValueError("La cuenta no admite una confirmación inicial.")
    # El instante se consulta después de una posible espera en las anclas.
    now = operation.now()
    challenge = EmailChallenge.objects.create(
        account_id=account_id,
        purpose=EmailChallenge.Purpose.EMAIL_CONFIRMATION,
        email_snapshot=accounts[0].email,
        key_version=policy.key_version,
        created_at=now,
        expires_at=now + timedelta(seconds=policy.ttl_seconds),
    )
    return ConfirmationState(
        challenge.pk,
        account_id,
        challenge.purpose,
        challenge.expires_at,
        None,
        None,
        challenge.key_version,
    )
