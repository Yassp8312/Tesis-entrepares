"""Casos de sesión: hechos vigentes y auditoría; HTTP y cookies quedan en config/api."""

from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID

from django.db import transaction

from core.correlation import OperationContext
from modules.academics.selectors import get_personal_verification
from modules.audit import commands as audit_commands
from modules.audit.contracts import ActorKind, AuditEntry, AuditProjection, AuditState, ContextKind
from modules.identity.selectors import lock_account_states
from modules.identity.selectors.sessions import get_account_identity, lock_login_account


class SessionGateway(Protocol):
    def authenticate(self, *, email: str, password: str) -> UUID | None: ...
    def establish(self, *, account_id: UUID) -> None: ...
    def current_account_id(self) -> UUID | None: ...
    def end(self) -> None: ...


class InvalidCredentials(Exception):
    def __init__(self):
        super().__init__("No se pudo autenticar la cuenta.")


class SessionRequired(Exception):
    def __init__(self):
        super().__init__("Se requiere una cuenta autenticada y activa.")


@dataclass(frozen=True, slots=True)
class OwnAccount:
    account_id: UUID
    email: str = field(repr=False)
    email_confirmed: bool
    personal_verified: bool


def _own_locked(account_id, operation):
    identity = get_account_identity(account_id=account_id, now=operation.now())
    verification = get_personal_verification(account_id=account_id)
    if identity is None or verification is None:
        raise SessionRequired()
    return OwnAccount(
        identity.account_id, identity.email, identity.email_confirmed, verification.is_verified
    )


def _audit(account_id, action, operation):
    audit_commands.append_event(
        entry=AuditEntry(
            ActorKind.ACCOUNT,
            ContextKind.PERSONAL,
            action,
            "identity.account",
            account_id,
            actor_account_id=account_id,
            after_state=AuditProjection(status=AuditState.ACTIVE)
            if action.endswith("login")
            else None,
        ),
        operation=operation,
    )


def login(
    *, email: str, password: str, gateway: SessionGateway, operation: OperationContext
) -> OwnAccount:
    if not isinstance(operation, OperationContext):
        raise TypeError("Se requiere contexto de operación del servidor.")
    if (
        type(email) is not str
        or not email.strip()
        or len(email.strip()) > 254
        or type(password) is not str
        or not password.strip()
        or len(password) > 128
    ):
        raise InvalidCredentials()
    with transaction.atomic():
        # Ancla antes de autenticar: una espera debe releer contraseña/habilitación.
        account = lock_login_account(email=email)
        candidate_id = gateway.authenticate(email=email.strip(), password=password)
        if account is None or not account.is_active or candidate_id != account.account_id:
            raise InvalidCredentials()
        result = _own_locked(account.account_id, operation)
        gateway.establish(account_id=account.account_id)
        _audit(account.account_id, "identity.session.login", operation)
        return result


def current_account(*, gateway: SessionGateway, operation: OperationContext) -> OwnAccount:
    if not isinstance(operation, OperationContext):
        raise TypeError("Se requiere contexto de operación del servidor.")
    account_id = gateway.current_account_id()
    if not isinstance(account_id, UUID):
        raise SessionRequired()
    with transaction.atomic():
        states = lock_account_states(account_ids=(account_id,))
        if not states or not states[0].is_active:
            raise SessionRequired()
        return _own_locked(account_id, operation)


def logout(*, gateway: SessionGateway, operation: OperationContext) -> None:
    if not isinstance(operation, OperationContext):
        raise TypeError("Se requiere contexto de operación del servidor.")
    with transaction.atomic():
        account_id = gateway.current_account_id()
        if isinstance(account_id, UUID):
            states = lock_account_states(account_ids=(account_id,))
            if states and states[0].is_active:
                _audit(account_id, "identity.session.logout", operation)
        gateway.end()
