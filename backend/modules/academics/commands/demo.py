"""Catálogo ficticio curado, solo para la demostración local."""

from modules.academics.models import AcademicScope, Discipline, Institution

INSTITUTIONS = (
    "Universidad de las Ciencias Informáticas",
    "Instituto Superior de Diseño",
    "Universidad de Ciencias Médicas de La Habana",
    "Universidad Tecnológica de La Habana",
)


def create_curated_catalog(*, careers):
    places = [
        Institution.objects.create(name=name, kind="university", origin="curated").pk
        for name in INSTITUTIONS
    ]
    disciplines = {
        name: Discipline.objects.create(name=name, origin="curated").pk for name in careers
    }
    root = AcademicScope.objects.create(
        institution_id=places[0], name="Universidad (ámbito de demostración)", kind="institution"
    )
    faculty = AcademicScope.objects.create(
        institution_id=places[0], parent=root, name="Facultad de demostración", kind="faculty"
    )
    return places, disciplines, faculty.pk
