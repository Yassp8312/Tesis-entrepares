"""M08 crea únicamente la concesión raíz exacta autorizada por SYS03."""

from django.db import IntegrityError, connection, transaction

from modules.access.contracts import ScopeKind
from modules.access.contracts.bootstrap import (
    CAPABILITIES,
    BootstrapAuthorization,
    BootstrapFailure,
    BootstrapReceipt,
)
from modules.access.contracts.catalog import DELEGABLE
from modules.access.models import Capability, Grant


def create_bootstrap_grant(*, authorization: BootstrapAuthorization, operation):
    if not connection.in_atomic_block:
        raise RuntimeError("La concesión inicial requiere transacción explícita.")
    if type(authorization) is not BootstrapAuthorization:
        raise TypeError("Se requiere una autorización interna explícita.")
    authorization.__post_init__()
    spec = authorization
    # get_or_create resuelve también dos primeras altas de catálogo concurrentes.
    capability, _ = Capability.objects.get_or_create(
        pk=spec.capability_code,
        defaults={"description": CAPABILITIES[spec.capability_code], "is_delegable": False},
    )
    capability = Capability.objects.select_for_update().get(pk=capability.pk)
    # Delegable solo si el catálogo adoptado lo declara para esa capacidad.
    if capability.is_delegable and spec.capability_code not in DELEGABLE:
        raise BootstrapFailure("state")
    fields = dict(
        account_id=spec.account_id,
        capability_id=spec.capability_code,
        scope_kind=spec.scope.kind.value,
        academic_scope_id=spec.scope.reference_id
        if spec.scope.kind is ScopeKind.ACADEMIC
        else None,
        organization_id=None,
        granted_by_id=spec.operator_id,
        parent_grant_id=None,
        source="bootstrap",
        valid_from=spec.valid_from,
        valid_until=spec.valid_until,
    )
    existing = Grant.objects.filter(pk=spec.grant_id).select_for_update().first()
    if existing is not None:
        if existing.ended_at is not None or any(
            getattr(existing, key) != value for key, value in fields.items()
        ):
            raise BootstrapFailure("state")
        return BootstrapReceipt(existing.pk, False)
    try:
        with transaction.atomic():
            row = Grant.objects.create(pk=spec.grant_id, **fields, created_at=operation.now())
    except IntegrityError as error:
        cause = error.__cause__
        if getattr(cause, "sqlstate", None) == "23505" and getattr(
            getattr(cause, "diag", None), "constraint_name", None
        ) in ("uq_t33_01", "access_grant_pkey"):
            raise BootstrapFailure("state") from None
        raise
    return BootstrapReceipt(row.pk, True)
