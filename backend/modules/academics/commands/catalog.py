"""M03: altas declaradas; crear una entrada no concede respaldo ni autoridad."""

from django.db.models.functions import Lower

from core.problems import Problem, invalid
from modules.academics.models import AcademicScope, Discipline, Institution
from modules.academics.selectors.catalog import scope_projection


def add_discipline(*, name, account_id):
    row = Discipline.objects.create(name=name, origin="declared", created_by_id=account_id)
    return {"id": row.pk, "name": row.name, "origin": row.origin}


def add_institution(*, name, kind, account_id):
    row = Institution.objects.create(
        name=name, kind=kind, origin="declared", created_by_id=account_id
    )
    return {"id": row.pk, "name": row.name, "origin": row.origin, "kind": row.kind}


def create_scope(*, institution_id, parent_id, name, kind):
    # El ancla institucional serializa las altas del mismo árbol.
    institution = Institution.objects.select_for_update().filter(pk=institution_id).first()
    if institution is None:
        raise invalid("institution_id", "not_found", "La institución no existe.")
    if parent_id:
        parent = AcademicScope.objects.filter(pk=parent_id).first()
        if parent is None or parent.institution_id != institution_id:
            raise invalid(
                "parent_id", "other_institution", "El ámbito superior debe ser de la institución."
            )
    if (
        AcademicScope.objects.alias(folded=Lower("name"))
        .filter(institution_id=institution_id, parent_id=parent_id, folded=name.lower())
        .exists()
    ):
        raise Problem("STATE_CONFLICT")
    return scope_projection(
        AcademicScope.objects.create(
            institution_id=institution_id, parent_id=parent_id, name=name, kind=kind
        )
    )
