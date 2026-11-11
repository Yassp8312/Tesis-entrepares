"""M01 posee las comprobaciones, la contraseña y su invalidación conjunta."""

from datetime import timedelta

from django.contrib.auth.hashers import is_password_usable
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import connection

from core.correlation import OperationContext
from modules.identity.commands.registration import PASSWORD_CODES
from modules.identity.contracts.password_reset import (
    InvalidPasswordReset,
    PasswordResetClaims,
    PasswordResetPolicy,
    PasswordResetReceipt,
)
from modules.identity.contracts.registration import RegistrationInputError, RegistrationIssue
from modules.identity.models import Account, EmailChallenge
from modules.identity.password_reset_signing import PasswordResetSigner
from modules.identity.selectors.confirmation import lock_confirmation_data
from modules.identity.selectors.password_reset import lock_reset_credentials
from modules.identity.selectors.sessions import lock_login_account


def _atomic():
    if not connection.in_atomic_block:
        raise RuntimeError("El restablecimiento requiere transacción del coordinador.")


def request_password_reset(*, email, policy: PasswordResetPolicy, operation: OperationContext):
    _atomic()
    if type(policy) is not PasswordResetPolicy or not isinstance(operation, OperationContext):
        raise TypeError("Se requieren política y contexto internos.")
    policy.__post_init__()
    try:
        if type(email) is not str:
            raise ValidationError("invalid")
        email = Account._meta.get_field("email").clean(email.strip(), None)
    except ValidationError:
        raise RegistrationInputError((RegistrationIssue("email", "invalid"),)) from None
    account = lock_login_account(email=email)
    if account is None or not account.is_active:
        return None
    credentials = lock_reset_credentials(account_id=account.account_id)
    now = operation.now()
    if credentials is None or not is_password_usable(credentials.password):
        return None
    current = (
        EmailChallenge.objects.filter(
            account_id=account.account_id,
            purpose="password_reset",
            email_snapshot=credentials.email,
            key_version=policy.key_version,
            consumed_at__isnull=True,
            invalidated_at__isnull=True,
            created_at__lte=now,
            expires_at__gt=now,
        )
        .select_for_update()
        .order_by("-created_at", "pk")
        .first()
    )
    if current and current.created_at > now - timedelta(seconds=60):
        return None
    EmailChallenge.objects.filter(
        account_id=account.account_id,
        purpose="password_reset",
        consumed_at__isnull=True,
        invalidated_at__isnull=True,
    ).update(invalidated_at=now)
    challenge = EmailChallenge.objects.create(
        account_id=account.account_id,
        purpose="password_reset",
        email_snapshot=credentials.email,
        key_version=policy.key_version,
        created_at=now,
        expires_at=now + timedelta(seconds=policy.ttl_seconds),
    )
    return lock_confirmation_data(challenge_id=challenge.pk, account_id=account.account_id)


def consume_password_reset(*, claims, new_password, signer, operation):
    _atomic()
    if (
        type(claims) is not PasswordResetClaims
        or type(signer) is not PasswordResetSigner
        or not isinstance(operation, OperationContext)
    ):
        raise TypeError("Se requieren firma y contexto internos.")
    # El coordinador retiene la cuenta antes de bloquear la comprobación.
    credentials = lock_reset_credentials(account_id=claims.account_id)
    data = lock_confirmation_data(challenge_id=claims.challenge_id, account_id=claims.account_id)
    now = operation.now()
    if (
        credentials is None
        or not is_password_usable(credentials.password)
        or data is None
        or data.purpose != "password_reset"
        or data.key_version != claims.key_version
        or data.key_version == "sample-only"
        or data.consumed_at is not None
        or data.invalidated_at is not None
        or not data.created_at <= now < data.expires_at
        or data.expires_at.isoformat() != claims.expires_at
        or data.email_snapshot != claims.email_snapshot
        or data.email_snapshot != credentials.email
        or not signer.matches_credentials(claims, credentials, now=now)
    ):
        raise InvalidPasswordReset()
    if type(new_password) is not str or not new_password.strip() or len(new_password) > 128:
        raise RegistrationInputError((RegistrationIssue("new_password", "invalid"),))
    account = Account.objects.get(pk=claims.account_id)
    try:
        validate_password(new_password, user=account)
    except ValidationError as error:
        codes = tuple(
            dict.fromkeys(
                item.code if item.code in PASSWORD_CODES else "password_policy"
                for item in error.error_list
            )
        )
        raise RegistrationInputError(
            tuple(RegistrationIssue("new_password", code) for code in codes)
        ) from None
    account.set_password(new_password)
    # Derivar el hash también consume tiempo: no confirmar si cruzó el vencimiento.
    now = operation.now()
    if not data.created_at <= now < data.expires_at:
        raise InvalidPasswordReset()
    account.save(update_fields=("password",))
    EmailChallenge.objects.filter(pk=data.challenge_id).update(consumed_at=now)
    EmailChallenge.objects.filter(
        account_id=claims.account_id,
        purpose="password_reset",
        consumed_at__isnull=True,
        invalidated_at__isnull=True,
    ).update(invalidated_at=now)
    return PasswordResetReceipt(claims.account_id, data.challenge_id)
