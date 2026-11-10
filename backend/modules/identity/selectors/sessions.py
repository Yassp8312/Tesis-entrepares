"""Anclas y hechos M01 para sesión; el adaptador usa la autenticación nativa."""

from uuid import UUID

from django.db import connection
from django.db.models import Exists, F, OuterRef, Value
from django.db.models.functions import Lower

from core.clock import as_utc
from modules.identity.contracts import LockedAccountState
from modules.identity.contracts.sessions import AccountIdentityState
from modules.identity.models import Account, EmailChallenge


def _atomic():
    if not connection.in_atomic_block:
        raise RuntimeError("La lectura de sesión requiere la transacción del coordinador.")


def lock_login_account(*, email: str) -> LockedAccountState | None:
    _atomic()
    if type(email) is not str:
        raise TypeError("El correo debe ser una cadena validada.")
    row = (
        Account.objects.alias(email_identity=Lower("email"))
        .filter(email_identity=Lower(Value(email.strip())))
        .select_for_update(of=("self",))
        .values_list("id", "is_active", "email")
        .first()
    )
    return LockedAccountState(*row) if row else None


def get_account_identity(*, account_id: UUID, now) -> AccountIdentityState | None:
    """El coordinador ya retiene el ancla; no deriva autoridad de la confirmación."""
    _atomic()
    if not isinstance(account_id, UUID):
        raise TypeError("Se requiere la referencia interna de la cuenta.")
    now = as_utc(now)
    confirmed = EmailChallenge.objects.filter(
        account_id=OuterRef("pk"),
        email_snapshot=OuterRef("email"),
        purpose="email_confirmation",
        invalidated_at__isnull=True,
        consumed_at__isnull=False,
        consumed_at__gte=F("created_at"),
        consumed_at__lt=F("expires_at"),
        consumed_at__lte=now,
    ).exclude(key_version="sample-only")
    row = (
        Account.objects.filter(pk=account_id, is_active=True)
        .annotate(confirmed=Exists(confirmed))
        .values_list("id", "email", "confirmed")
        .first()
    )
    return AccountIdentityState(*row) if row else None
