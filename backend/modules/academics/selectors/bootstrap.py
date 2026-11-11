"""M03 contrasta el ámbito existente y su cadena bajo anclas institucionales."""

from django.db import connection

from modules.academics.models import AcademicScope, Institution


def lock_bootstrap_scope(*, scope_id):
    if not connection.in_atomic_block:
        raise RuntimeError("El ámbito requiere transacción del coordinador.")
    institution_id = (
        AcademicScope.objects.filter(pk=scope_id).values_list("institution_id", flat=True).first()
    )
    institution = Institution.objects.filter(pk=institution_id).select_for_update().first()
    if institution is None or institution.origin != "curated":
        return False
    rows = dict(
        AcademicScope.objects.filter(institution_id=institution_id)
        .order_by("pk")
        .select_for_update(of=("self",))
        .values_list("id", "parent_id")
    )
    seen = set()
    while scope_id is not None:
        if scope_id in seen or scope_id not in rows:
            return False
        seen.add(scope_id)
        scope_id = rows[scope_id]
    return True
