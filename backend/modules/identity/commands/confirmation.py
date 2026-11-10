"""M01 crea/reutiliza comprobaciones y consume únicamente el estado actual bloqueado."""

from datetime import timedelta

from django.db import connection

from core.correlation import OperationContext
from modules.identity.contracts.confirmation import (
    ConfirmationClaims,
    ConfirmedEmail,
    InvalidConfirmation,
)
from modules.identity.contracts.registration import EmailConfirmationPolicy
from modules.identity.models import EmailChallenge
from modules.identity.selectors import lock_account_states
from modules.identity.selectors.confirmation import lock_confirmation_data


def _atomic():
    if not connection.in_atomic_block:
        raise RuntimeError("La escritura requiere transacción del coordinador.")


def request_confirmation(
    *, account_id, policy: EmailConfirmationPolicy, operation: OperationContext
):
    _atomic()
    if type(policy) is not EmailConfirmationPolicy or not isinstance(operation, OperationContext):
        raise TypeError("La solicitud requiere política y contexto internos.")
    policy.__post_init__()
    accounts = lock_account_states(account_ids=(account_id,))
    if not accounts or not accounts[0].is_active:
        raise InvalidConfirmation()
    account = accounts[0]
    now = operation.now()
    current = (
        EmailChallenge.objects.filter(
            account_id=account_id,
            purpose="email_confirmation",
            email_snapshot=account.email,
            key_version=policy.key_version,
            consumed_at__isnull=True,
            invalidated_at__isnull=True,
            created_at__lte=now,
            expires_at__gt=now,
        )
        .order_by("-created_at", "pk")
        .select_for_update()
        .first()
    )
    # Límite técnico por cuenta. Repetir no prolonga el enlace ni reencola el envío.
    if current and current.created_at > now - timedelta(seconds=60):
        return lock_confirmation_data(challenge_id=current.pk, account_id=account_id), False
    EmailChallenge.objects.filter(
        account_id=account_id,
        purpose="email_confirmation",
        consumed_at__isnull=True,
        invalidated_at__isnull=True,
    ).update(invalidated_at=now)
    current = EmailChallenge.objects.create(
        account_id=account_id,
        purpose="email_confirmation",
        email_snapshot=account.email,
        key_version=policy.key_version,
        created_at=now,
        expires_at=now + timedelta(seconds=policy.ttl_seconds),
    )
    return lock_confirmation_data(challenge_id=current.pk, account_id=account_id), True


def consume_confirmation(
    *, claims: ConfirmationClaims, operation: OperationContext
) -> ConfirmedEmail:
    _atomic()
    if type(claims) is not ConfirmationClaims or not isinstance(operation, OperationContext):
        raise TypeError("Se requieren referencias verificadas y contexto del servidor.")
    accounts = lock_account_states(account_ids=(claims.account_id,))
    data = lock_confirmation_data(challenge_id=claims.challenge_id, account_id=claims.account_id)
    now = operation.now()
    if (
        not accounts
        or not accounts[0].is_active
        or data is None
        or data.purpose != "email_confirmation"
        or data.key_version != claims.key_version
        or data.key_version == "sample-only"
        or data.consumed_at is not None
        or data.invalidated_at is not None
        or not data.created_at <= now < data.expires_at
        or data.expires_at.isoformat() != claims.expires_at
        or data.email_snapshot != claims.email_snapshot
        or accounts[0].email != data.email_snapshot
    ):
        raise InvalidConfirmation()
    EmailChallenge.objects.filter(pk=data.challenge_id).update(consumed_at=now)
    return ConfirmedEmail(data.account_id, data.challenge_id, now, data.email_snapshot)
