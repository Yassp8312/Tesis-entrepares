"""Datos ficticios de demostración creados con los casos reales, no por inserción directa."""

from django.db import transaction

from application import academics, opportunities, organizations, profiles, publications
from application.authority import Session
from application.bootstrap import bootstrap_authority
from config.demo import (
    ADMIN_CAPABILITIES,
    FACULTY_CAPABILITIES,
    demo_id,
    root_id,
)
from core.correlation import OperationContext
from modules.academics.commands.demo import create_curated_catalog
from modules.access.commands.grants import sync_capabilities
from modules.access.contracts import Scope, ScopeKind
from modules.access.contracts.bootstrap import BootstrapAuthorization
from modules.identity.commands import create_account

PEOPLE = {
    "admin": ("Elena Prado", "Administración de la demostración."),
    "facultad": ("Marta Quiñones", "Vicedecana ficticia que revisa respaldos de su facultad."),
    "ana": ("Ana Torres", "Me interesa conectar el análisis de datos con la salud."),
    "daniel": ("Daniel Vega", "Diseño de interfaces y experiencias de aprendizaje."),
    "clara": ("Clara Mora", "Busco proyectos de salud comunitaria con base tecnológica."),
    "luis": ("Luis Ferrer", "Energías renovables y sistemas embebidos."),
}
EDUCATION = {
    "admin": ("Ciencias de la Información", 0, "graduate"),
    "facultad": ("Ingeniería en Ciencias Informáticas", 0, "graduate"),
    "ana": ("Bioinformática", 0, "student"),
    "daniel": ("Diseño de Comunicación Visual", 1, "graduate"),
    "clara": ("Medicina", 2, "student"),
    "luis": ("Ingeniería Eléctrica", 3, "student"),
}
OPPORTUNITIES = (
    (
        "ana",
        None,
        "Visualización de datos ambientales",
        "Queremos hacer comprensibles los datos ambientales para facilitar su interpretación. "
        "Buscamos personas que complementen el trabajo técnico con conocimientos del área.",
        "Informática y medio ambiente",
        ["Interpretación de variables ambientales", "Diseño de información"],
        ("2500.00", "CUP", "collaboration", "one_off"),
    ),
    (
        "daniel",
        None,
        "Material accesible para personas sordas",
        "Prototipo de materiales de estudio con lengua de señas. Hay diseño y guion; falta "
        "desarrollo y acompañamiento pedagógico.",
        "Educación",
        ["Desarrollo web", "Pedagogía o interpretación de lengua de señas"],
        None,
    ),
    (
        "clara",
        "entidad",
        "Registro de temperatura para farmacias",
        "Sensor de bajo costo que avise cuando un refrigerador sale del rango permitido.",
        "Salud y electrónica",
        ["Electrónica y sistemas embebidos", "Buenas prácticas de almacenamiento"],
        ("400.00", "USD", "project", "monthly"),
    ),
)


def _grant(owner, account_id, operator_id, code, scope, operation, password):
    bootstrap_authority(
        authorization=BootstrapAuthorization(
            root_id(owner, code),
            operator_id,
            account_id,
            code,
            scope,
            operation.now(),
            None,
            demo_id("procedimiento"),
            demo_id("evidencia"),
            "0" * 64,
        ),
        operator_password=password,
        operation=operation,
    )


def seed(*, password, policy, operation: OperationContext):
    """Todo o nada. Una cuenta ya existente detiene la carga sin modificarla."""
    with transaction.atomic():
        sync_capabilities()
        accounts = {
            key: create_account(email=f"{key}@demo.entrepares.test", password=password).account_id
            for key in PEOPLE
        }
        sessions = {key: Session(pk, policy, operation) for key, pk in accounts.items()}
        places, careers, scope_id = create_curated_catalog(
            careers=[row[0] for row in EDUCATION.values()]
        )
        for code in ADMIN_CAPABILITIES:
            _grant(
                "admin", accounts["admin"], accounts["admin"], code, Scope(), operation, password
            )
        for code in FACULTY_CAPABILITIES:
            _grant(
                "facultad",
                accounts["facultad"],
                accounts["admin"],
                code,
                Scope(ScopeKind.ACADEMIC, scope_id),
                operation,
                password,
            )
        for key, (name, bio) in PEOPLE.items():
            career, place, condition = EDUCATION[key]
            profiles.save_own_profile(
                sessions[key],
                full_name=name,
                bio=bio,
                experience_summary=None,
                experience_years=None,
                interests=bio,
                expected_updated_at=None,
                educations=[
                    {
                        "discipline_id": careers[career],
                        "institution_id": places[place],
                        "condition": condition,
                    }
                ],
                contacts=[
                    {
                        "kind": "email",
                        "value": f"{key}@example.org",
                        "label": None,
                        "is_visible": True,
                    }
                ],
                merits=[],
            )
        for key in ("ana", "daniel", "clara"):
            request = academics.request_verification(
                sessions[key],
                academic_scope_id=scope_id,
                evidence_reference="Respaldo ficticio de demostración",
            )
            academics.decide_verification(
                sessions["facultad"],
                verification_id=request["id"],
                decision="approved",
                reason="Aprobación ficticia de demostración",
            )
        # Luis queda pendiente para poder recorrer la cola de revisión.
        academics.request_verification(
            sessions["luis"],
            academic_scope_id=scope_id,
            evidence_reference="Expediente ficticio pendiente",
        )
        organization = organizations.request_organization(
            sessions["clara"],
            name="Taller Faro (entidad ficticia)",
            kind="private",
            institution_id=None,
            description="Proyectos tecnológicos para pequeños servicios de salud.",
            evidence_reference="Documentos ficticios",
        )
        organizations.decide(
            sessions["admin"],
            verification_id=organization["id"],
            decision="approved",
            reason="Aprobación ficticia de demostración",
            evidence_reference="Reunión ficticia",
        )
        first = None
        for author, owner, title, description, area, needs, funding in OPPORTUNITIES:
            row = opportunities.publish(
                sessions[author],
                organization_id=organization["organization_id"] if owner else None,
                title=title,
                description=description,
                area=area,
                responsible_label=PEOPLE[author][0],
                needs=[{"description": item, "discipline_id": None} for item in needs],
                funding=dict(
                    zip(
                        ("estimated_amount", "currency_code", "coverage", "payment_kind"),
                        funding,
                        strict=True,
                    ),
                    payment_detail=None,
                )
                if funding
                else None,
                public_contacts=[
                    {"kind": "email", "value": f"{author}@example.org", "label": None}
                ],
            )
            first = first or row
        publications.publish(
            sessions["daniel"],
            kind="news",
            title="Primer prototipo de los materiales accesibles",
            body="Terminamos el primer prototipo y lo estamos probando con un grupo pequeño.",
            event=None,
        )
        day = operation.now().date()
        publications.publish(
            sessions["clara"],
            organization_id=organization["organization_id"],
            kind="event",
            title="Encuentro de tecnología y salud",
            body="Una tarde para presentar ideas y encontrar con quién hacerlas.",
            event={
                "event_date": day.replace(year=day.year + 1, day=1),
                "start_time": "15:00:00",
                "time_zone": "America/Havana",
                "mode": "in_person",
                "venue": "Salón ficticio de demostración, La Habana",
                "participation_url": "https://example.org/encuentro",
                "contact": None,
            },
        )
        publications.highlight(sessions["admin"], target={"kind": "opportunity", "id": first["id"]})
        academics.award_researcher(
            sessions["facultad"],
            account_id=accounts["ana"],
            academic_scope_id=scope_id,
            source_request_id=None,
            justification="Distinción ficticia de demostración",
        )
    return [f"{key}@demo.entrepares.test" for key in PEOPLE]
