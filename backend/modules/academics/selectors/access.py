"""M03: grafo académico delimitado a las instituciones de las concesiones propias."""

from django.db import connection

from modules.academics.models import AcademicScope, Institution
from modules.access.contracts import AcademicScopeFacts


def lock_access_scopes(*, scope_ids, lock=True):
    if lock and not connection.in_atomic_block:
        raise RuntimeError("El grafo académico requiere transacción explícita.")
    institutions = tuple(
        AcademicScope.objects.filter(pk__in=scope_ids).values_list("institution_id", flat=True)
    )
    if not lock:
        return tuple(
            AcademicScopeFacts(*row)
            for row in AcademicScope.objects.filter(institution_id__in=institutions)
            .order_by("pk")
            .values_list("id", "institution_id", "parent_id")
        )
    tuple(
        Institution.objects.filter(pk__in=institutions)
        .order_by("pk")
        .select_for_update(of=("self",))
        .values_list("pk", flat=True)
    )
    return tuple(
        AcademicScopeFacts(*row)
        for row in AcademicScope.objects.filter(institution_id__in=institutions)
        .order_by("pk")
        .select_for_update(of=("self",))
        .values_list("id", "institution_id", "parent_id")
    )
