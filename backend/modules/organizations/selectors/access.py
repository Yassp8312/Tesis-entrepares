"""M04: representaciones propias abiertas y estado de sus entidades bajo anclas."""

from django.db import connection

from modules.organizations.contracts.access import OwnRepresentation
from modules.organizations.models import Organization, OrganizationVerification, Representation


def lock_own_representations(*, account_id, lock=True, organization_ids=()):
    if lock and not connection.in_atomic_block:
        raise RuntimeError("Las representaciones requieren transacción explícita.")
    ids = tuple(
        Representation.objects.filter(account_id=account_id, revoked_at__isnull=True).values_list(
            "organization_id", flat=True
        )
    )
    organizations = Organization.objects.filter(pk__in={*ids, *organization_ids}).order_by("pk")
    if lock:
        organizations = organizations.select_for_update(of=("self",))
    organizations = dict(organizations.values_list("id", "name"))
    if lock:
        tuple(
            OrganizationVerification.objects.filter(organization_id__in=organizations)
            .order_by("pk")
            .select_for_update(of=("self",))
            .values_list("pk", flat=True)
        )
    rows = Representation.objects.filter(
        account_id=account_id, organization_id__in=organizations, revoked_at__isnull=True
    ).order_by("organization_id", "pk")
    if lock:
        rows = rows.select_for_update(of=("self",))
    rows = tuple(rows.values_list("id", "organization_id", "created_at"))
    verified = set(
        OrganizationVerification.objects.filter(
            organization_id__in=organizations, status="approved"
        ).values_list("organization_id", flat=True)
    )
    return tuple(
        OwnRepresentation(
            pk,
            organization_id,
            organizations[organization_id],
            created_at,
            organization_id in verified,
        )
        for pk, organization_id, created_at in rows
    )
