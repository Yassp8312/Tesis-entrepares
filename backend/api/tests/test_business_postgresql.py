"""SP04–SP16: recorridos de negocio, permisos AP01–AP26 y contrato en PostgreSQL."""

import json
from datetime import timedelta
from uuid import uuid4

import pytest
from django.conf import settings as django_settings
from django.contrib.auth.hashers import MD5PasswordHasher
from django.utils import timezone

from application.demo import seed
from config.policies import operational_policy
from core.clock import SystemClock
from core.correlation import OperationContext
from modules.academics.models import AcademicScope, ResearcherAward
from modules.access.models import Grant
from modules.audit.models import AuditEvent
from modules.identity.models import Account
from modules.moderation.models import Measure, Report
from modules.notifications.models import Notice
from modules.opportunities.models import LifecycleEvent, Opportunity
from modules.organizations.models import Organization, Representation
from modules.profiles.models import Contact, Education, Profile
from modules.publications.models import Highlight, Publication

from .business import EXERCISED, PASSWORD, Api, configure, contract, person

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db]


@pytest.fixture
def world(settings):
    settings.PASSWORD_HASHERS = [f"{MD5PasswordHasher.__module__}.{MD5PasswordHasher.__name__}"]
    configure(settings)
    seed(
        password=PASSWORD,
        policy=operational_policy(),
        operation=OperationContext.start(clock=SystemClock()),
    )
    apis = {
        name: Api(person(name)) for name in ("admin", "facultad", "ana", "daniel", "clara", "luis")
    }
    apis["visitante"] = Api()
    apis["nuevo"] = Api(Account.objects.create_user("nuevo@example.invalid", PASSWORD))
    apis["org"] = Organization.objects.get()
    return apis


def opportunity(**changes):
    return {
        "title": "Proyecto sintético",
        "description": "Descripción sintética",
        "area": "Área de ensayo",
        "responsible_label": "Responsable sintético",
        "needs": [{"description": "Una necesidad", "discipline_id": None}],
        "funding": None,
        "public_contacts": [{"kind": "phone", "value": "5555 1234", "label": None}],
        **changes,
    }


def event(**changes):
    return {
        "event_date": "2027-05-20",
        "start_time": "10:30:00",
        "time_zone": "America/Havana",
        "mode": "hybrid",
        "venue": "Lugar sintético",
        "participation_url": "https://example.org/evento",
        "contact": None,
        **changes,
    }


def publication(kind="news", **changes):
    return {
        "kind": kind,
        "title": "Novedad sintética",
        "body": "Contenido sintético",
        "event": event() if kind == "event" else None,
        **changes,
    }


def profile_input(api, **changes):
    current = api.get("me/profile/")
    return {
        **{
            key: current[key]
            for key in ("full_name", "bio", "experience_summary", "experience_years", "interests")
        },
        "expected_updated_at": current["updated_at"],
        "educations": [
            {
                "discipline_id": row["discipline"]["id"],
                "institution_id": row["institution"]["id"],
                "condition": row["condition"],
            }
            for row in current["educations"]
        ],
        "contacts": [
            {key: row[key] for key in ("kind", "value", "label", "is_visible")}
            for row in current["contacts"]
        ],
        "merits": current["merits"],
        **changes,
    }


# SP04 -----------------------------------------------------------------------------


def test_profile_lifecycle_keeps_history_and_rejects_stale_edits(world):
    api = world["nuevo"]
    api.get("me/profile/", 404, "NOT_FOUND")
    career = api.post("catalog/disciplines/", {"name": "Lutería sintética"})
    place = api.post("catalog/institutions/", {"name": "Escuela sintética", "kind": "other"})
    assert career["origin"] == place["origin"] == "declared"
    assert world["visitante"].get("catalog/disciplines/", q="LUTERIA")["count"] == 1
    body = {
        "full_name": "Persona Nueva",
        "bio": None,
        "experience_summary": None,
        "experience_years": "2.5",
        "interests": "Madera",
        "expected_updated_at": None,
        "educations": [
            {"discipline_id": career["id"], "institution_id": place["id"], "condition": "student"}
        ],
        "contacts": [
            {
                "kind": "telegram",
                "value": "https://t.me/persona_nueva",
                "label": None,
                "is_visible": True,
            },
            {
                "kind": "email",
                "value": "oculto@example.org",
                "label": "Privado",
                "is_visible": False,
            },
        ],
        "merits": [{"title": "Premio declarado", "description": None, "awarded_on": "2025-01-31"}],
    }
    first = api("PUT", "me/profile/", body)
    assert first["contacts"][0]["external_url"] == "https://t.me/persona_nueva"
    assert first["personal_verified"] is False and first["experience_years"] == "2.5"
    api("PUT", "me/profile/", body, 409, "VERSION_CONFLICT")

    # Carrera introducida mediante «Otra»: localizable por quien consulta la bolsa.
    found = world["ana"].get("directory/profiles/", q="luteria")
    assert [row["full_name"] for row in found["results"]] == ["Persona Nueva"]
    detail = world["ana"].get(f"directory/profiles/{first['id']}/")
    assert [row["kind"] for row in detail["contacts"]] == ["telegram"]
    assert "oculto@example.org" not in str(detail) and "nuevo@example.invalid" not in str(detail)

    graduate = [{**body["educations"][0], "condition": "graduate"}]
    second = api(
        "PUT",
        "me/profile/",
        {**body, "educations": graduate, "expected_updated_at": first["updated_at"]},
    )
    assert second["educations"][0]["condition"] == "graduate"
    rows = Education.objects.filter(profile_id=first["id"])
    assert rows.count() == 2 and rows.filter(ended_at__isnull=True).count() == 1


@pytest.mark.parametrize(
    "changes,path",
    [
        ({"contacts": []}, "contacts"),
        (
            {
                "contacts": [
                    {"kind": "email", "value": "a@b.org", "label": None, "is_visible": False}
                ]
            },
            "contacts",
        ),
        (
            {
                "contacts": [
                    {"kind": "phone", "value": "javascript:1", "label": None, "is_visible": True}
                ]
            },
            "contacts[0].value",
        ),
        ({"educations": []}, "educations"),
        ({"full_name": "   "}, "full_name"),
        ({"experience_years": "-1.0"}, "experience_years"),
        ({"personal_verified": True}, "personal_verified"),
        ({"account_id": str(uuid4())}, "account_id"),
        ({"is_complete": False}, "is_complete"),
    ],
)
def test_profile_rejects_invalid_or_privileged_fields_without_changes(world, changes, path):
    api = world["ana"]
    before = api.get("me/profile/")
    problem = api("PUT", "me/profile/", profile_input(api, **changes), 400, "VALIDATION_ERROR")
    assert path in [row["path"] for row in problem["fields"]], problem
    assert api.get("me/profile/") == before


def test_unknown_catalog_entry_is_rejected(world):
    api = world["ana"]
    body = profile_input(api)
    body["educations"][0]["discipline_id"] = str(uuid4())
    problem = api("PUT", "me/profile/", body, 400)
    assert problem["fields"][0]["path"] == "educations[0].discipline_id"


# SP06 -----------------------------------------------------------------------------


def test_directory_permissions_ap02_to_ap05_and_ap26(world):
    listing = "directory/profiles/"
    luis = Profile.objects.get(full_name="Luis Ferrer")
    world["visitante"].get(listing, 403, "AUTH_REQUIRED")
    world["luis"].get(listing, 403, "FORBIDDEN")
    world["luis"].get(f"{listing}{luis.pk}/", 403, "FORBIDDEN")
    names = [row["full_name"] for row in world["ana"].get(listing)["results"]]
    assert names == sorted(names, key=str.lower) and "Luis Ferrer" in names
    detail = world["ana"].get(f"{listing}{luis.pk}/")
    assert detail["personal_verified"] is False
    summary = world["ana"].get(listing, q="ferrer")["results"][0]
    assert "contacts" not in summary
    # Sin contacto visible deja de estar completo y no aparece ni por acceso directo.
    Contact.objects.filter(profile=luis).update(is_visible=False)
    world["ana"].get(f"{listing}{luis.pk}/", 404, "NOT_FOUND")
    assert world["ana"].get(listing, q="ferrer")["count"] == 0


def test_directory_filters_apply_to_the_same_education(world):
    api = world["ana"]
    clara = Profile.objects.get(full_name="Clara Mora")
    row = clara.education_records.get()
    base = {"discipline_id": row.discipline_id, "institution_id": row.institution_id}
    assert api.get("directory/profiles/", condition="student", **base)["count"] == 1
    assert api.get("directory/profiles/", condition="graduate", **base)["count"] == 0
    found = api.get("directory/profiles/", researcher="true")
    assert [item["full_name"] for item in found["results"]] == ["Ana Torres"]
    api.get("directory/profiles/", 400, page=99)


def test_researcher_filter_needs_its_decision_but_base_search_does_not(world, settings):
    settings.ACCESS_POLICY_REFERENCES = "{}"
    world["ana"].get("directory/profiles/", 503, "POLICY_NOT_CONFIGURED", researcher="true")
    assert world["ana"].get("directory/profiles/")["count"] == 6


def test_changing_affiliation_keeps_access(world):
    api = world["ana"]
    place = api.post("catalog/institutions/", {"name": "Otra sintética", "kind": "university"})
    body = profile_input(api)
    body["educations"][0]["institution_id"] = place["id"]
    changed = api("PUT", "me/profile/", body)
    assert changed["educations"][0]["declaration_status"] == "self_declared"
    assert changed["personal_verified"] is True
    api.get("directory/profiles/")


# SP05 -----------------------------------------------------------------------------


def pending(world):
    return world["facultad"].get("academic/verifications/", status="pending")["results"][0]


def test_manual_verification_enables_access_and_is_decided_once(world):
    row = pending(world)
    url = f"academic/verifications/{row['id']}/"
    for name in ("ana", "luis", "admin"):
        world[name].get("academic/verifications/", 403, "FORBIDDEN")
        world[name].get(url, 403, "FORBIDDEN")
        world[name].post(url + "decision/", {"decision": "approved", "reason": "No"}, 403)
    world["facultad"].get(url)
    result = world["facultad"].post(
        url + "decision/", {"decision": "approved", "reason": "Respaldo revisado"}, 200
    )
    assert result["status"] == "approved"
    world["facultad"].post(
        url + "decision/", {"decision": "rejected", "reason": "Otra"}, 409, "STATE_CONFLICT"
    )
    world["luis"].get("directory/profiles/")
    own = world["luis"].get("me/verifications/")["results"][0]
    assert "decided_by" not in own and own["decision_reason"] == "Respaldo revisado"
    scope = row["academic_scope_id"]
    world["luis"].post("me/verifications/", {"academic_scope_id": scope}, 409, "STATE_CONFLICT")


def test_verification_requires_reviewed_evidence_and_a_competent_scope(world):
    api = world["nuevo"]
    scopes = api.get("catalog/academic-scopes/")["results"]
    faculty = next(row for row in scopes if row["kind"] == "faculty")
    root = next(row for row in scopes if row["kind"] == "institution")
    problem = api.post("me/verifications/", {"academic_scope_id": root["id"]}, 400)
    assert problem["fields"][0]["code"] == "without_reviewer"
    row = api.post("me/verifications/", {"academic_scope_id": faculty["id"]})
    decision = f"academic/verifications/{row['id']}/decision/"
    problem = world["facultad"].post(decision, {"decision": "approved", "reason": "Sí"}, 400)
    assert problem["fields"][0]["path"] == "evidence_reference"
    world["facultad"].post(
        decision,
        {"decision": "approved", "reason": "Sí", "evidence_reference": "Carta revisada"},
        200,
    )


def test_review_is_limited_to_the_academic_scope(world):
    """Una facultad ajena no lista, abre ni resuelve el expediente."""
    admin = world["admin"]
    place = admin.post("catalog/institutions/", {"name": "Ajena sintética", "kind": "university"})
    scope = admin.post(
        "governance/academic-scopes/",
        {"institution_id": place["id"], "parent_id": None, "name": "Ajena", "kind": "institution"},
    )
    other = Account.objects.create_user("ajena@example.invalid", PASSWORD)
    grant = Grant.objects.create(
        account=other,
        capability_id="academics.verification.review",
        scope_kind="academic",
        academic_scope_id=scope["id"],
        granted_by=other,
        source="bootstrap",
    )
    django_settings.ACCESS_TRUSTED_ROOT_IDS.append(str(grant.pk))
    row = pending(world)
    api = Api(other)
    assert api.get("academic/verifications/")["count"] == 0
    api.get(f"academic/verifications/{row['id']}/", 403, "FORBIDDEN")
    api.post(
        f"academic/verifications/{row['id']}/decision/",
        {"decision": "approved", "reason": "Ajeno"},
        403,
    )


def test_scopes_reject_foreign_parents_duplicates_and_missing_authority(world):
    admin, faculty = world["admin"], world["facultad"]
    scopes = admin.get("catalog/academic-scopes/")["results"]
    parent = next(row for row in scopes if row["kind"] == "faculty")
    root = next(row for row in scopes if row["kind"] == "institution")
    body = {
        "institution_id": parent["institution_id"],
        "parent_id": parent["id"],
        "name": "Carrera sintética",
        "kind": "career",
    }
    created = faculty.post("governance/academic-scopes/", body)
    assert created["parent_id"] == parent["id"]
    faculty.post("governance/academic-scopes/", body, 409, "STATE_CONFLICT")
    faculty.post("governance/academic-scopes/", {**body, "parent_id": root["id"]}, 403)
    faculty.post("governance/academic-scopes/", {**body, "parent_id": None}, 403)
    world["ana"].post("governance/academic-scopes/", body, 403, "FORBIDDEN")
    place = admin.post("catalog/institutions/", {"name": "Distinta", "kind": "university"})
    admin.post("governance/academic-scopes/", {**body, "institution_id": place["id"]}, 400)


def test_delegation_chain_is_bounded_and_ends_with_its_source(world):
    faculty, daniel = world["facultad"], world["daniel"]
    offered = faculty.get("governance/delegable-capabilities/")["results"]
    codes = {row["code"] for row in offered}
    assert "academics.verification.review" in codes and "academics.scope.manage" not in codes
    scope = pending(world)["academic_scope_id"]
    body = {
        "account_id": str(daniel.account_id),
        "capability_code": "academics.verification.review",
        "scope_kind": "academic",
        "academic_scope_id": scope,
        "organization_id": None,
        "parent_grant_id": None,
        "valid_until": None,
    }
    daniel.post("governance/grants/", body, 403, "FORBIDDEN")
    faculty.post("governance/grants/", {**body, "capability_code": "academics.scope.manage"}, 403)
    faculty.post("governance/grants/", {**body, "account_id": str(faculty.account_id)}, 400)
    faculty.post("governance/grants/", {**body, "account_id": str(uuid4())}, 400)
    faculty.post("governance/grants/", {**body, "source": "bootstrap"}, 400)
    grant = faculty.post("governance/grants/", body)
    assert grant["source"] == "delegation"
    faculty.post("governance/grants/", body, 409, "STATE_CONFLICT")
    assert daniel.get("academic/verifications/", status="pending")["count"] == 1
    # Quien recibe la facultad no la transmite.
    daniel.get("governance/delegable-capabilities/", 403, "FORBIDDEN")
    daniel.post("governance/grants/", {**body, "account_id": str(world["ana"].account_id)}, 403)
    assert faculty.get("governance/grants/", academic_scope_id=scope)["count"] >= 2
    daniel.post(f"governance/grants/{grant['id']}/end/", {"reason": "Propio"}, 403)
    faculty.post(f"governance/grants/{grant['id']}/end/", {"reason": "Fin"}, 200)
    faculty.post(f"governance/grants/{grant['id']}/end/", {"reason": "Fin"}, 409)
    # La misma sesión abierta deja de tener la facultad en la petición siguiente.
    daniel.get("academic/verifications/", 403, "FORBIDDEN")
    root = Grant.objects.get(pk=grant["parent_grant_id"])
    faculty.post(f"governance/grants/{root.pk}/end/", {"reason": "Raíz"}, 403)


def test_delegation_stops_when_its_ancestor_ends(world):
    faculty, daniel = world["facultad"], world["daniel"]
    grant = faculty.post(
        "governance/grants/",
        {
            "account_id": str(daniel.account_id),
            "capability_code": "academics.verification.review",
            "scope_kind": "academic",
            "academic_scope_id": pending(world)["academic_scope_id"],
            "organization_id": None,
            "parent_grant_id": None,
            "valid_until": None,
        },
    )
    daniel.get("academic/verifications/")
    Grant.objects.filter(pk=grant["parent_grant_id"]).update(
        ended_at=timezone.now(), ended_by=faculty.account_id, end_reason="Sintético"
    )
    daniel.get("academic/verifications/", 403, "FORBIDDEN")


def test_domains_are_proposals_until_recognized(world):
    admin = world["admin"]
    place = admin.get("catalog/institutions/", q="informáticas")["results"][0]
    body = {
        "domain_ascii": "Estudiantes.UCI.cu",
        "institution_id": place["id"],
        "evidence_reference": "Oficio sintético",
    }
    world["ana"].get("governance/institutional-domains/", 403, "FORBIDDEN")
    world["facultad"].post("governance/institutional-domains/", body, 403)
    row = admin.post("governance/institutional-domains/", body)
    assert row["domain_ascii"] == "estudiantes.uci.cu" and row["status"] == "pending"
    admin.post("governance/institutional-domains/", body, 409, "STATE_CONFLICT")
    for bad in ("gmail.com", "uci", "a b.cu", "@uci.cu", "1.2.3.4"):
        admin.post("governance/institutional-domains/", {**body, "domain_ascii": bad}, 400)
    url = f"governance/institutional-domains/{row['id']}/decision/"
    decision = {"status": "recognized", "reason": "Revisado", "evidence_reference": "Acta"}
    assert admin.post(url, decision, 200)["status"] == "recognized"
    admin.post(url, decision, 409, "STATE_CONFLICT")
    assert admin.post(url, {**decision, "status": "withdrawn"}, 200)["status"] == "withdrawn"
    assert admin.get("governance/institutional-domains/")["count"] == 1
    admin.post(f"governance/institutional-domains/{uuid4()}/decision/", decision, 404)


# SP13 -----------------------------------------------------------------------------


def test_researcher_distinction_request_decision_and_direct_award(world):
    faculty, clara = world["facultad"], world["clara"]
    scope = pending(world)["academic_scope_id"]
    body = {
        "account_id": str(clara.account_id),
        "academic_scope_id": scope,
        "justification": "Trabajo sintético",
    }
    world["daniel"].post("academic/researcher-requests/", body, 403, "FORBIDDEN")
    world["daniel"].get("academic/researcher-requests/", 403, "FORBIDDEN")
    row = faculty.post("academic/researcher-requests/", body)
    faculty.post("academic/researcher-requests/", body, 409, "STATE_CONFLICT")
    assert not clara.get("me/profile/")["researcher_badges"]
    url = f"academic/researcher-requests/{row['id']}/decision/"
    world["admin"].post(url, {"decision": "approved", "reason": "No"}, 403)
    assert (
        faculty.post(url, {"decision": "approved", "reason": "Sí"}, 200)["decision"] == "approved"
    )
    faculty.post(url, {"decision": "rejected", "reason": "No"}, 409)
    assert len(clara.get("me/profile/")["researcher_badges"]) == 1
    direct = {**body, "account_id": str(world["daniel"].account_id), "source_request_id": None}
    faculty.post("academic/researcher-awards/", {**direct, "source_request_id": row["id"]}, 400)
    faculty.post("academic/researcher-awards/", direct)
    faculty.post("academic/researcher-awards/", direct, 409, "STATE_CONFLICT")
    own = {**direct, "account_id": str(faculty.account_id)}
    faculty.post("academic/researcher-awards/", own, 403, "FORBIDDEN")
    assert faculty.get("academic/researcher-requests/")["count"] == 1


def test_researcher_award_ends_with_history_and_can_be_granted_again(world):
    faculty, url = world["facultad"], "academic/researcher-awards/"
    row = next(
        item
        for item in faculty.get(url)["results"]
        if item["account_id"] == str(world["ana"].account_id)
    )
    assert row["ended_at"] is None
    for name in ("ana", "admin"):
        world[name].get(url, 403, "FORBIDDEN")
        world[name].post(f"{url}{row['id']}/end/", {"reason": "Ajeno"}, 403, "FORBIDDEN")
    faculty.post(f"{url}{uuid4()}/end/", {"reason": "Nada"}, 404, "NOT_FOUND")
    ended = faculty.post(f"{url}{row['id']}/end/", {"reason": "Se otorgó por error"}, 200)
    assert ended["ended_by"] == str(faculty.account_id)
    assert ended["justification"].startswith(row["justification"])
    assert "Se otorgó por error" in ended["justification"]
    faculty.post(f"{url}{row['id']}/end/", {"reason": "Otra vez"}, 409, "STATE_CONFLICT")
    assert world["ana"].get("me/profile/")["researcher_badges"] == []
    assert world["ana"].get("directory/profiles/", researcher="true")["count"] == 0
    grant = {
        "account_id": row["account_id"],
        "academic_scope_id": row["academic_scope_id"],
        "source_request_id": None,
        "justification": "Nueva revisión",
    }
    faculty.post(url, grant)
    assert len(world["ana"].get("me/profile/")["researcher_badges"]) == 1
    assert faculty.get(url, academic_scope_id=row["academic_scope_id"])["count"] == 2


def test_nobody_ends_their_own_award_nor_one_from_another_scope(world):
    faculty, url = world["facultad"], "academic/researcher-awards/"
    row = ResearcherAward.objects.get()
    ResearcherAward.objects.filter(pk=row.pk).update(account_id=faculty.account_id)
    faculty.post(f"{url}{row.pk}/end/", {"reason": "Propia"}, 403, "FORBIDDEN")
    other = AcademicScope.objects.create(
        institution=row.academic_scope.institution,
        parent=row.academic_scope.parent,
        name="Otra facultad",
        kind="faculty",
    )
    ResearcherAward.objects.filter(pk=row.pk).update(
        account_id=world["ana"].account_id, academic_scope=other
    )
    assert faculty.get(url)["count"] == 0
    faculty.post(f"{url}{row.pk}/end/", {"reason": "Otro ámbito"}, 403, "FORBIDDEN")


# SP07 y SP08 ----------------------------------------------------------------------


def request_organization(api, **changes):
    return api.post(
        "me/organization-requests/",
        {
            "name": "Entidad nueva",
            "kind": "private",
            "institution_id": None,
            "description": None,
            "evidence_reference": "Documento privado",
            **changes,
        },
    )


def test_organization_request_review_and_first_representative(world):
    luis, admin = world["luis"], world["admin"]
    row = request_organization(luis)
    organization = row["organization_id"]
    luis.get(f"me/organization-requests/{row['id']}/")
    assert luis.get("me/organization-requests/")["count"] == 1
    world["ana"].get(f"me/organization-requests/{row['id']}/", 404, "NOT_FOUND")
    world["ana"].get("administration/organization-verifications/", 403, "FORBIDDEN")
    # Pendiente: ni pública, ni gestionable, ni sirve de contexto.
    world["visitante"].get(f"organizations/{organization}/", 404, "NOT_FOUND")
    luis.get(f"organizations/{organization}/manage/", 403, "FORBIDDEN")
    Api(person("luis"), organization).get("directory/profiles/", 403, "FORBIDDEN")
    url = f"administration/organization-verifications/{row['id']}/"
    admin.get(url)
    assert admin.get("administration/organization-verifications/")["count"] == 2
    admin.post(url + "decision/", {"decision": "approved", "reason": "Sin acta"}, 400)
    assert not Representation.objects.filter(organization_id=organization).exists()
    admin.post(
        url + "decision/",
        {"decision": "approved", "reason": "Revisado", "evidence_reference": "Reunión"},
        200,
    )
    public = world["visitante"].get(f"organizations/{organization}/")
    assert set(public) == {"id", "name", "kind", "description", "verified"}
    managed = luis.get(f"organizations/{organization}/manage/")
    # Representar no verifica a la persona ni le abre la publicación personal (RF23).
    assert luis.get("me/access/")["personal_verified"] is False
    luis.post("me/opportunities/", opportunity(), 403, "FORBIDDEN")
    Api(person("luis"), organization).get("directory/profiles/")
    patch = {"description": "Nueva", "expected_updated_at": managed["updated_at"]}
    changed = luis("PATCH", f"organizations/{organization}/manage/", patch)
    assert changed["description"] == "Nueva" and changed["name"] == managed["name"]
    luis("PATCH", f"organizations/{organization}/manage/", patch, 409, "VERSION_CONFLICT")
    luis("PATCH", f"organizations/{organization}/manage/", {**patch, "verified": False}, 400)


def test_kind_without_procedure_is_not_approved_and_nobody_approves_their_own(world):
    decision = {"decision": "approved", "reason": "Sí", "evidence_reference": "Acta"}
    row = request_organization(world["luis"], kind="state_other")
    url = f"administration/organization-verifications/{row['id']}/decision/"
    world["admin"].post(url, decision, 503, "POLICY_NOT_CONFIGURED")
    rejected = world["admin"].post(url, {"decision": "rejected", "reason": "No"}, 200)
    assert rejected["status"] == "rejected"
    own = request_organization(world["admin"])
    world["admin"].post(
        f"administration/organization-verifications/{own['id']}/decision/", decision, 403
    )


def test_representatives_have_equal_powers_and_the_last_one_stays(world):
    clara, luis, organization = world["clara"], world["luis"], world["org"].pk
    base = f"organizations/{organization}/"
    first = clara.get(base + "representatives/")["results"][0]
    clara.post(
        base + f"representatives/{first['id']}/revoke/", {"reason": "Sola"}, 409, "STATE_CONFLICT"
    )
    luis.get(base + "representatives/", 403, "FORBIDDEN")
    row = clara.post(base + "representatives/", {"account_id": str(luis.account_id)})
    clara.post(base + "representatives/", {"account_id": str(luis.account_id)}, 409)
    clara.post(base + "representatives/", {"account_id": str(uuid4())}, 400)
    # AP10: gestiona lo que publicó otra persona de la misma entidad.
    item = luis.get(base + "opportunities/")["results"][0]
    assert item["author_id"] == str(clara.account_id)
    luis(
        "PATCH", base + f"opportunities/{item['id']}/", {"title": "Editado", "expected_version": 1}
    )
    luis.post(base + f"representatives/{first['id']}/revoke/", {"reason": "Relevo"}, 200)
    # AP09: sesión abierta de quien fue retirada; el contenido conserva su titular.
    clara.get(base + "manage/", 403, "FORBIDDEN")
    clara.post(base + "opportunities/", opportunity(), 403, "FORBIDDEN")
    clara(
        "PATCH", base + f"opportunities/{item['id']}/", {"title": "X", "expected_version": 2}, 403
    )
    kept = Opportunity.objects.get(pk=item["id"])
    assert kept.owner_organization_id == organization and kept.author_id == clara.account_id
    clara.get("directory/profiles/")
    assert row["revoked_at"] is None


def test_invalid_context_never_falls_back_to_personal(world):
    for value in (str(uuid4()), "no-uuid", str(world["org"].pk)):
        response = world["ana"].client.get(
            "/api/v1/directory/profiles/", headers={"X-Organization-ID": value}
        )
        assert response.status_code == (400 if value == "no-uuid" else 403)


# SP09 a SP11 ----------------------------------------------------------------------


def test_personal_publication_is_atomic_public_and_owned(world):
    daniel, visitor = world["daniel"], world["visitante"]
    funding = {
        "estimated_amount": "150.50",
        "currency_code": "USD",
        "coverage": "project",
        "payment_kind": "other",
        "payment_detail": "Por entregas",
    }
    row = daniel.post("me/opportunities/", opportunity(funding=funding))
    assert row["owner"] == {"kind": "personal"} and row["author_id"] == str(daniel.account_id)
    assert row["public_contacts"][0]["value"] == "+5355551234"
    listing = visitor.get("opportunities/")
    dates = [item["published_at"] for item in listing["results"]]
    assert listing["results"][0]["id"] == row["id"] and dates == sorted(dates, reverse=True)
    public = visitor.get(f"opportunities/{row['id']}/")
    for private in ("owner_account_id", "author_id", "row_version", "visibility"):
        assert private not in public
    assert str(daniel.account_id) not in str(public)
    assert visitor.get("opportunities/", funded="true", q="sintetico")["count"] == 1
    assert visitor.get("opportunities/", funded="false", q="sintetico")["count"] == 0
    assert visitor.get("opportunities/", area="AREA de ensayo")["count"] == 1
    assert Notice.objects.filter(opportunity_id=row["id"], cancelled_at=None).count() == 1
    assert LifecycleEvent.objects.get(opportunity_id=row["id"]).event_kind == "publish"


@pytest.mark.parametrize(
    "changes",
    [
        {"needs": []},
        {"public_contacts": []},
        {"title": ""},
        {"owner_account_id": str(uuid4())},
        {"author_id": str(uuid4())},
        {"expires_at": "2099-01-01T00:00:00Z"},
        {"lifecycle": "active"},
        {"visibility": "visible"},
        {"needs": [{"description": "X", "discipline_id": str(uuid4())}]},
        {"public_contacts": [{"kind": "email", "value": "no-es-correo", "label": None}]},
        {
            "funding": {
                "estimated_amount": "10.00",
                "currency_code": "XYZ",
                "coverage": "project",
                "payment_kind": "one_off",
                "payment_detail": None,
            }
        },
        {
            "funding": {
                "estimated_amount": "10.00",
                "currency_code": "CUP",
                "coverage": "project",
                "payment_kind": "other",
                "payment_detail": None,
            }
        },
        {"funding": {"estimated_amount": "-1.00", "currency_code": "CUP"}},
    ],
)
def test_invalid_opportunity_leaves_no_partial_rows(world, changes):
    def counts():
        models = (Opportunity, Notice, LifecycleEvent, AuditEvent)
        return [model.objects.count() for model in models]

    before = counts()
    world["ana"].post("me/opportunities/", opportunity(**changes), 400, "VALIDATION_ERROR")
    assert counts() == before


def test_unverified_or_foreign_people_cannot_publish_or_manage(world):
    world["luis"].post("me/opportunities/", opportunity(), 403, "FORBIDDEN")
    world["luis"].post("me/publications/", publication(), 403, "FORBIDDEN")
    world["visitante"].post("me/opportunities/", opportunity(), 403, "AUTH_REQUIRED")
    row = world["ana"].get("me/opportunities/")["results"][0]
    url = f"me/opportunities/{row['id']}/"
    daniel = world["daniel"]
    daniel.get(url, 404, "NOT_FOUND")
    daniel.get(url + "history/", 404, "NOT_FOUND")
    daniel("PATCH", url, {"title": "Ajeno", "expected_version": 1}, 404)
    for action in ("close", "extend", "reactivate"):
        daniel.post(url + action + "/", {"expected_version": 1}, 404)
    # AP08: otra entidad no alcanza el recurso, ni siquiera con un contexto propio válido.
    foreign = f"organizations/{world['org'].pk}/opportunities/{row['id']}/"
    world["clara"].get(foreign, 404, "NOT_FOUND")


def test_edit_versions_and_partial_replacement(world):
    ana = world["ana"]
    row = ana.get("me/opportunities/")["results"][0]
    url = f"me/opportunities/{row['id']}/"
    changed = ana("PATCH", url, {"funding": None, "expected_version": row["row_version"]})
    assert changed["funding"] is None and changed["needs"] == row["needs"]
    ana(
        "PATCH",
        url,
        {"title": "Viejo", "expected_version": row["row_version"]},
        409,
        "VERSION_CONFLICT",
    )
    ana("PATCH", url, {"expected_version": changed["row_version"]}, 400)
    ana("PATCH", url, {"lifecycle": "closed", "expected_version": changed["row_version"]}, 400)


def test_validity_transitions_history_and_notices(world):
    ana = world["ana"]
    row = ana.get("me/opportunities/")["results"][0]
    url = f"me/opportunities/{row['id']}/"

    def act(action, status=200, code=None):
        version = Opportunity.objects.get(pk=row["id"]).row_version
        return ana.post(url + action + "/", {"expected_version": version}, status, code)

    act("reactivate", 409, "STATE_CONFLICT")
    extended = act("extend")
    assert extended["validity_revision"] == 2
    notices = Notice.objects.filter(opportunity_id=row["id"])
    assert notices.get(cancelled_at=None).validity_revision == 2
    ana.post(url + "close/", {"expected_version": 1}, 409, "VERSION_CONFLICT")
    assert act("close")["lifecycle"] == "closed"
    assert not notices.filter(cancelled_at=None).exists()
    world["visitante"].get(f"opportunities/{row['id']}/", 404, "NOT_FOUND")
    act("extend", 409, "STATE_CONFLICT")
    assert act("reactivate")["lifecycle"] == "active"
    kinds = [item["event_kind"] for item in ana.get(url + "history/")["results"]]
    assert kinds == ["reactivate", "close", "extend", "publish"]
    ana.post(url + "extend/", {"expected_version": 4, "expires_at": "2099-01-01T00:00:00Z"}, 400)


def test_overdue_opportunity_is_not_active_before_the_scheduler_runs(world):
    ana = world["ana"]
    row = ana.get("me/opportunities/")["results"][0]
    now = timezone.now()
    Opportunity.objects.filter(pk=row["id"]).update(
        published_at=now - timedelta(days=40), expires_at=now - timedelta(days=1)
    )
    url = f"me/opportunities/{row['id']}/"
    world["visitante"].get(f"opportunities/{row['id']}/", 404, "NOT_FOUND")
    assert ana.get(url)["lifecycle"] == "expired"
    ana.post(url + "extend/", {"expected_version": 1}, 409, "STATE_CONFLICT")
    assert ana.post(url + "reactivate/", {"expected_version": 1}, 200)["lifecycle"] == "active"
    kinds = [item["event_kind"] for item in ana.get(url + "history/")["results"]]
    assert kinds == ["reactivate", "expire", "publish"]


def test_organization_routes_share_rules_and_keep_context(world):
    clara, base = world["clara"], f"organizations/{world['org'].pk}/"
    row = clara.post(base + "opportunities/", opportunity())
    assert row["owner"]["kind"] == "organization" and row["owner_account_id"] is None
    url = base + f"opportunities/{row['id']}/"
    clara.get(f"me/opportunities/{row['id']}/", 404, "NOT_FOUND")
    clara.get(url)
    for version, action in ((1, "extend"), (2, "close"), (3, "reactivate")):
        clara.post(url + action + "/", {"expected_version": version}, 200)
    assert clara.get(url + "history/")["count"] == 4
    news = clara.post(base + "publications/", publication("event"))
    url = base + f"publications/{news['id']}/"
    clara.get(url)
    assert clara.get(base + "publications/")["count"] == 2
    changed = clara("PUT", url, {**publication(), "expected_version": 1})
    assert changed["kind"] == "news" and changed["event"] is None
    assert clara.post(url + "withdraw/", {"expected_version": 2}, 200)["status"] == "withdrawn"


# SP12 -----------------------------------------------------------------------------


def test_publications_are_public_editable_and_withdrawable(world):
    daniel, visitor = world["daniel"], world["visitante"]
    row = daniel.post("me/publications/", publication("event"))
    public = visitor.get(f"publications/{row['id']}/")
    assert public["event"]["time_zone"] == "America/Havana" and "author_id" not in public
    assert visitor.get("publications/", kind="event")["count"] == 2
    url = f"me/publications/{row['id']}/"
    daniel.get(url)
    assert daniel.get("me/publications/")["count"] == 2
    world["ana"].get(url, 404, "NOT_FOUND")
    contact = {"kind": "whatsapp", "value": "+53 5555 1234", "label": None}
    body = publication("event", event=event(participation_url=None, contact=contact))
    changed = daniel("PUT", url, {**body, "expected_version": 1})
    assert changed["event"]["contact"]["value"] == "+5355551234"
    assert changed["published_at"] == row["published_at"]
    daniel("PUT", url, {**body, "expected_version": 1}, 409, "VERSION_CONFLICT")
    daniel.post(url + "withdraw/", {"expected_version": 2}, 200)
    visitor.get(f"publications/{row['id']}/", 404, "NOT_FOUND")
    daniel("PUT", url, {**body, "expected_version": 3}, 409, "STATE_CONFLICT")
    assert Publication.objects.filter(pk=row["id"]).exists()


@pytest.mark.parametrize(
    "body",
    [
        publication("news", event=event()),
        publication("event", event=None),
        publication("event", event=event(participation_url=None)),
        publication("event", event=event(participation_url="javascript:alert(1)")),
        publication("event", event=event(participation_url="ftp://example.org/x")),
        publication("event", event=event(venue=None)),
        publication("event", event=event(time_zone="Marte/Base")),
        publication("event", event=event(event_date="2027-02-30")),
        publication(status="published"),
    ],
)
def test_invalid_publications_are_rejected(world, body):
    before = Publication.objects.count()
    world["ana"].post("me/publications/", body, 400, "VALIDATION_ERROR")
    assert Publication.objects.count() == before


# SP13 destacados --------------------------------------------------------------------


def test_highlights_need_capability_and_do_not_repeat(world):
    admin, visitor = world["admin"], world["visitante"]
    row = visitor.get("publications/", kind="news")["results"][0]
    body = {"target": {"kind": "publication", "id": row["id"]}}
    world["daniel"].post("governance/highlights/", body, 403, "FORBIDDEN")
    world["daniel"].get("governance/highlights/", 403, "FORBIDDEN")
    item = admin.post("governance/highlights/", body)
    admin.post("governance/highlights/", body, 409, "STATE_CONFLICT")
    assert visitor.get(f"publications/{row['id']}/")["is_highlighted"] is True
    # El plazo termina por sí solo y permite destacar de nuevo.
    now = timezone.now()
    Highlight.objects.filter(pk=item["id"]).update(
        starts_at=now - timedelta(days=20), ends_at=now - timedelta(days=1)
    )
    assert visitor.get(f"publications/{row['id']}/")["is_highlighted"] is False
    again = admin.post("governance/highlights/", body)
    revoke = f"governance/highlights/{again['id']}/revoke/"
    admin.post(revoke, {"reason": "Cambio editorial"}, 200)
    admin.post(revoke, {"reason": "Cambio editorial"}, 409, "STATE_CONFLICT")
    assert admin.get("governance/highlights/")["count"] == 3
    missing = {"target": {"kind": "opportunity", "id": str(uuid4())}}
    admin.post("governance/highlights/", missing, 400, "VALIDATION_ERROR")


# SP14 y SP15 -------------------------------------------------------------------------


def make_report(world, reporter="daniel", owner="ana"):
    row = world[owner].get("me/opportunities/")["results"][0]
    receipt = world[reporter].post(
        "reports/", {"target": {"kind": "opportunity", "id": row["id"]}, "reason": "Motivo"}
    )
    return row, receipt


def ban(world, name="ana", **changes):
    return {
        "kind": "ban",
        "account_id": str(world[name].account_id),
        "note": "Alcance sintético",
        "ends_at": None,
        "restrictions": [{"capability_code": "opportunities.publish", "context_kind": "both"}],
        **changes,
    }


def decision(**changes):
    return {
        "outcome": "violation",
        "reason": "Infracción sintética",
        "content_action": "none",
        "measures": [],
        **changes,
    }


def test_report_does_not_sanction_and_only_moderation_reads_it(world):
    row, receipt = make_report(world)
    assert set(receipt) == {"id", "submitted_at", "status"}
    world["visitante"].get(f"opportunities/{row['id']}/")
    assert not Measure.objects.exists()
    body = {"target": {"kind": "opportunity", "id": row["id"]}, "reason": "Otra vez"}
    world["daniel"].post("reports/", body, 409, "STATE_CONFLICT")
    world["ana"].post("reports/", body, 409, "STATE_CONFLICT")
    world["luis"].post("reports/", body, 403, "FORBIDDEN")
    missing = {"target": {"kind": "publication", "id": str(uuid4())}, "reason": "Nada"}
    world["daniel"].post("reports/", missing, 400, "VALIDATION_ERROR")
    for name in ("ana", "daniel", "facultad"):
        world[name].get("administration/reports/", 403, "FORBIDDEN")
        world[name].get(f"administration/reports/{receipt['id']}/", 403, "FORBIDDEN")
    assert world["admin"].get("administration/reports/")["count"] == 1
    url = f"administration/reports/{receipt['id']}/"
    world["admin"].get(url)
    result = world["admin"].post(url + "decision/", decision(outcome="no_violation"), 200)
    assert result["content_action"] == "none"
    world["admin"].post(url + "decision/", decision(), 409, "STATE_CONFLICT")
    assert world["daniel"].get("me/reports/")["results"][0]["status"] == "resolved"
    world["visitante"].get(f"opportunities/{row['id']}/")


def test_decision_applies_visibility_and_measures_together(world):
    row, receipt = make_report(world)
    url = f"administration/reports/{receipt['id']}/decision/"
    warning = {"kind": "warning", "account_id": str(world["ana"].account_id), "note": None}
    admin = world["admin"]
    foreign = {**warning, "account_id": str(world["daniel"].account_id)}
    admin.post(url, decision(measures=[foreign]), 400)
    admin.post(url, decision(outcome="no_violation", measures=[warning]), 400)
    forbidden = [{"capability_code": "moderation.request_review", "context_kind": "both"}]
    admin.post(url, decision(measures=[ban(world, restrictions=forbidden)]), 400)
    past = (timezone.now() - timedelta(days=1)).isoformat()
    # El fallo de la medida revierte también la ocultación.
    admin.post(url, decision(content_action="hide", measures=[ban(world, ends_at=past)]), 400)
    assert Opportunity.objects.get(pk=row["id"]).visibility == "visible"
    assert not Report.objects.get(pk=receipt["id"]).decisions.exists()
    admin.post(url, decision(content_action="hide", measures=[warning]), 200)
    world["visitante"].get(f"opportunities/{row['id']}/", 404, "NOT_FOUND")
    own = world["ana"].get(f"me/opportunities/{row['id']}/")
    assert own["visibility"] == "hidden" and own["lifecycle"] == "active"
    # La vigencia no elude la ocultación.
    world["ana"].post(
        f"me/opportunities/{row['id']}/extend/", {"expected_version": own["row_version"]}, 409
    )
    # Una advertencia no bloquea.
    world["ana"].post("me/opportunities/", opportunity())


def test_ban_blocks_the_action_in_both_contexts_but_never_the_review(world):
    ana, admin = world["ana"], world["admin"]
    Representation.objects.create(
        organization=world["org"], account_id=ana.account_id, granted_by_id=ana.account_id
    )
    _, receipt = make_report(world)
    admin.post(
        f"administration/reports/{receipt['id']}/decision/", decision(measures=[ban(world)]), 200
    )
    ana.post("me/opportunities/", opportunity(), 403, "FORBIDDEN")
    ana.post(f"organizations/{world['org'].pk}/opportunities/", opportunity(), 403, "FORBIDDEN")
    ana.post("me/publications/", publication())
    assert ana.get("me/access/")["restriction_summary"]
    measure = ana.get("me/measures/")["results"][0]
    ana.get(f"me/measures/{measure['id']}/")
    world["daniel"].get(f"me/measures/{measure['id']}/", 404, "NOT_FOUND")
    url = f"me/measures/{measure['id']}/review-requests/"
    world["daniel"].post(url, {"reason": "Ajena"}, 404, "NOT_FOUND")
    request = ana.post(url, {"reason": "Creo que es un error"})
    ana.post(url, {"reason": "Repetida"}, 409, "STATE_CONFLICT")
    ana.post("me/opportunities/", opportunity(), 403)
    assert ana.get("me/measure-review-requests/")["results"][0]["resolution"] is None
    ana.get("administration/measure-review-requests/", 403, "FORBIDDEN")
    review = f"administration/measure-review-requests/{request['id']}/"
    admin.get(review)
    assert admin.get("administration/measure-review-requests/")["count"] == 1
    ends = (timezone.now() + timedelta(days=3)).isoformat()
    replacement = ban(
        world,
        ends_at=ends,
        restrictions=[{"capability_code": "publications.publish", "context_kind": "personal"}],
    )
    body = {"outcome": "replaced", "reason": "Se reduce", "replacement": replacement}
    other = {**replacement, "account_id": str(world["daniel"].account_id)}
    admin.post(review + "decision/", {**body, "replacement": other}, 400)
    admin.post(review + "decision/", {**body, "replacement": None}, 400)
    assert admin.post(review + "decision/", body, 200)["replacement_measure_id"]
    admin.post(review + "decision/", {**body, "outcome": "upheld", "replacement": None}, 409)
    ana.post("me/opportunities/", opportunity())
    ana.post("me/publications/", publication(), 403, "FORBIDDEN")
    assert (
        ana.get("me/measure-review-requests/")["results"][0]["resolution"]["outcome"] == "replaced"
    )


def test_ban_requires_defined_scope_and_working_review(world, settings):
    _, receipt = make_report(world)
    settings.ACCESS_POLICY_REFERENCES = "{}"
    world["admin"].post(
        f"administration/reports/{receipt['id']}/decision/",
        decision(measures=[ban(world)]),
        503,
        "POLICY_NOT_CONFIGURED",
    )
    assert not Measure.objects.exists()


def hide(world, content_action="hide"):
    row, receipt = make_report(world)
    world["admin"].post(
        f"administration/reports/{receipt['id']}/decision/",
        decision(content_action=content_action),
        200,
    )
    return {"target": {"kind": "opportunity", "id": row["id"]}, "reason": "Fue un error"}


def test_hidden_content_can_be_shown_again_and_keeps_both_reasons(world):
    admin, listing = world["admin"], "administration/hidden-content/"
    body = hide(world)
    url = f"opportunities/{body['target']['id']}/"
    for name in ("ana", "daniel", "facultad"):
        world[name].get(listing, 403, "FORBIDDEN")
        world[name].post(listing + "restore/", body, 403, "FORBIDDEN")
    assert admin.get(listing, kind="publication")["count"] == 0
    row = admin.get(listing)["results"][0]
    assert row["id"] == body["target"]["id"] and row["reason"] == "Infracción sintética"
    before = world["ana"].get("me/" + url)
    admin.post(listing + "restore/", {**body, "reason": " "}, 400)
    admin.post(listing + "restore/", body, 200)
    admin.post(listing + "restore/", body, 409, "STATE_CONFLICT")
    assert world["visitante"].get(url)["expires_at"] == before["expires_at"]
    assert admin.get(listing)["count"] == 0
    kept = Report.objects.get().decisions.get()
    assert kept.content_action == "hide"
    assert "Infracción sintética" in kept.reason and "Fue un error" in kept.reason
    assert AuditEvent.objects.filter(action_code="moderation.restore").count() == 1
    # Una edición abierta antes de restaurar no pisa el estado nuevo.
    stale = {"title": "Tardía", "expected_version": before["row_version"]}
    world["ana"]("PATCH", "me/" + url, stale, 409, "VERSION_CONFLICT")


def test_hidden_publication_is_restored_too(world):
    row = world["ana"].post("me/publications/", publication())
    target = {"kind": "publication", "id": row["id"]}
    receipt = world["daniel"].post("reports/", {"target": target, "reason": "Motivo"})
    world["admin"].post(
        f"administration/reports/{receipt['id']}/decision/", decision(content_action="hide"), 200
    )
    world["visitante"].get(f"publications/{row['id']}/", 404)
    assert world["admin"].get("administration/hidden-content/", kind="publication")["count"] == 1
    body = {"target": target, "reason": "Fue un error"}
    world["admin"].post("administration/hidden-content/restore/", body, 200)
    world["visitante"].get(f"publications/{row['id']}/")


def test_removed_own_or_unknown_content_is_not_restored(world):
    body, url = hide(world, "remove"), "administration/hidden-content/restore/"
    assert world["admin"].get("administration/hidden-content/")["count"] == 0
    world["admin"].post(url, body, 409, "STATE_CONFLICT")
    unknown = {**body, "target": {"kind": "opportunity", "id": str(uuid4())}}
    world["admin"].post(url, unknown, 400, "VALIDATION_ERROR")
    admin = person("admin")
    Opportunity.objects.filter(pk=body["target"]["id"]).update(
        owner_account=admin, author=admin, visibility="hidden"
    )
    world["admin"].post(url, body, 403, "FORBIDDEN")


def test_restoring_content_does_not_lift_the_measure(world):
    row, receipt = make_report(world)
    world["admin"].post(
        f"administration/reports/{receipt['id']}/decision/",
        decision(content_action="hide", measures=[ban(world)]),
        200,
    )
    body = {"target": {"kind": "opportunity", "id": row["id"]}, "reason": "Fue un error"}
    world["admin"].post("administration/hidden-content/restore/", body, 200)
    world["ana"].post("me/opportunities/", opportunity(), 403, "FORBIDDEN")


def test_moderators_do_not_judge_their_own_content(world):
    admin = person("admin")
    row = Opportunity.objects.filter(owner_account__isnull=False).first()
    Opportunity.objects.filter(pk=row.pk).update(owner_account=admin, author=admin)
    receipt = world["daniel"].post(
        "reports/", {"target": {"kind": "opportunity", "id": str(row.pk)}, "reason": "Motivo"}
    )
    world["admin"].post(f"administration/reports/{receipt['id']}/decision/", decision(), 403)


def test_audit_is_minimal_and_restricted(world, settings):
    admin = world["admin"]
    for name in ("ana", "facultad", "luis"):
        world[name].get("administration/audit-events/", 403, "FORBIDDEN")
    listing = admin.get("administration/audit-events/", page_size=100)
    text = str(listing)
    assert listing["count"] > 20
    for private in ("@demo.entrepares.test", "ficticio", "@example.org", PASSWORD):
        assert private not in text
    row = listing["results"][0]
    admin.get(f"administration/audit-events/{row['id']}/")
    same = admin.get("administration/audit-events/", action_code=row["action_code"])
    assert {item["action_code"] for item in same["results"]} == {row["action_code"]}
    admin.get("administration/audit-events/", resource_id=row["resource_id"])
    settings.ACCESS_ALLOWED_AUDIT_TYPES = ["moderation"]
    assert admin.get("administration/audit-events/")["count"] == 0
    admin.get(f"administration/audit-events/{row['id']}/", 404, "NOT_FOUND")
    settings.ACCESS_ALLOWED_AUDIT_TYPES = []
    admin.get("administration/audit-events/", 403, "FORBIDDEN")


# SP16 -----------------------------------------------------------------------------


def test_every_contract_operation_has_a_published_route():
    from django.urls import Resolver404, resolve

    missing = []
    for (method, template), operation in contract()[1].items():
        path = "/api/v1/" + "/".join(
            str(uuid4()) if part.startswith("{") else part for part in template
        )
        try:
            view = resolve(path + "/").func.cls
        except Resolver404:
            missing.append(operation["x-contract-id"])
            continue
        if not hasattr(view, method.lower()):
            missing.append(operation["x-contract-id"])
    assert missing == []


def test_every_mutation_rejects_a_missing_csrf_token(world):
    from django.urls import resolve

    checked = 0
    for (method, template), _ in contract()[1].items():
        if method == "GET":
            continue
        path = (
            "/api/v1/"
            + "/".join(str(uuid4()) if part.startswith("{") else part for part in template)
            + "/"
        )
        resolve(path)
        response = world["admin"].client.generic(
            method, path, "{}", content_type="application/json"
        )
        assert response.status_code == 403 and response.json()["code"] == "CSRF_FAILED", path
        checked += 1
    assert checked >= 45


def test_every_private_operation_rejects_an_anonymous_visitor(world):
    """Solo queda abierto lo que el contrato declara público."""
    public = {"API001", "API016", "API018", "API037", "API043", "API044", "API061", "API062"}
    for (method, template), operation in contract()[1].items():
        if method != "GET" or operation["x-contract-id"] in public:
            continue
        path = "/".join(str(uuid4()) if part.startswith("{") else part for part in template) + "/"
        response = world["visitante"].client.get("/api/v1/" + path)
        assert (response.status_code, response.json()["code"]) == (403, "AUTH_REQUIRED"), path


def test_writes_and_contact_reads_are_limited_per_account(world, settings):
    settings.IDENTITY_LIMITS_OVERRIDES = json.dumps(
        {
            "global_ip": [1_000_000, 60],
            "business_write": [1_000_000, 60, 2, 60],
            "directory_detail": [1_000_000, 60, 2, 60],
        }
    )
    for expected in (201, 201, 429):
        world["ana"].post("catalog/disciplines/", {"name": "Repetida"}, expected)
    world["clara"].post("catalog/disciplines/", {"name": "Otra persona"})
    profile = Profile.objects.first()
    for expected in (200, 200, 429):
        world["ana"].get(f"directory/profiles/{profile.pk}/", expected)
    world["ana"].get("directory/profiles/")


def test_stored_markup_is_returned_as_inert_json(world):
    text = "<img src=x onerror=alert(1)>"
    row = world["ana"].post("me/opportunities/", opportunity(title=text))
    response = world["visitante"].client.get(f"/api/v1/opportunities/{row['id']}/")
    assert response["Content-Type"] == "application/json"
    assert response["X-Content-Type-Options"] == "nosniff" and response.json()["title"] == text


def test_business_operations_were_checked_against_the_contract():
    """Se ejecuta al final del módulo: cada operación de negocio devolvió una forma válida."""
    expected = {f"API{n:03}" for n in [*range(12, 95), *range(98, 104)]}
    if len(EXERCISED) > 60:
        assert expected - EXERCISED == set()


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("ANÁLISIS de energia", 1),
        ("ano 100% (beta)", 1),
        ("a.lisis", 0),
        (".*", 0),
        ("(", 1),
        ("[", 0),
        ("\\", 0),
        ("***:(?i)a", 0),
        ("(a+)+$", 0),
    ],
)
def test_search_ignores_accents_and_takes_every_symbol_literally(world, query, expected):
    world["ana"].post(
        "me/opportunities/",
        opportunity(title="Análisis de ENERGÍA", description="Año 100% (beta)"),
    )
    found = world["visitante"].get("opportunities/", q=query)["results"]
    assert len([row for row in found if row["title"] == "Análisis de ENERGÍA"]) == expected
