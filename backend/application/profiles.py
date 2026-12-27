"""SP04 y SP06: perfil propio, catálogos declarables y bolsa autorizada."""

from django.db import transaction

from application.authority import load_authority, organization_context, owned
from core.problems import Problem, invalid
from modules.academics.commands import catalog as catalog_commands
from modules.academics.selectors import catalog
from modules.access.contracts import Action, Condition, ResourceFacts, ResourceKind
from modules.audit.contracts import AuditReason, AuditState
from modules.profiles.commands.profile import replace_profile
from modules.profiles.selectors import profile as profiles


def institutions(session, *, q=None, page, page_size):
    return catalog.list_institutions(q=q, page=page, page_size=page_size)


def disciplines(session, *, q=None, page, page_size):
    return catalog.list_disciplines(q=q, page=page, page_size=page_size)


def add_institution(session, *, name, kind):
    with transaction.atomic():
        authority = load_authority(session, lock=True)
        result = catalog_commands.add_institution(
            name=name, kind=kind, account_id=authority.account_id
        )
        authority.audit(
            "academics.institution.declare",
            "academics.institution",
            result["id"],
            reason=AuditReason.CREATED,
        )
        return result


def add_discipline(session, *, name):
    with transaction.atomic():
        authority = load_authority(session, lock=True)
        result = catalog_commands.add_discipline(name=name, account_id=authority.account_id)
        authority.audit(
            "academics.discipline.declare",
            "academics.discipline",
            result["id"],
            reason=AuditReason.CREATED,
        )
        return result


def _with_catalog(rows):
    """Añade nombres de catálogo y respaldos sin duplicarlos en M02."""
    rows = list(rows)
    items = [item for row in rows for item in row["educations"]]
    names = catalog.describe_disciplines(item["discipline_id"] for item in items)
    places = catalog.describe_institutions(item["institution_id"] for item in items)
    accounts = [row["account_id"] for row in rows]
    verified, badges = catalog.verified_accounts(accounts), catalog.active_badges(accounts)
    return [
        {
            **row,
            "educations": [
                {
                    "id": item["id"],
                    "discipline": names[item["discipline_id"]],
                    "institution": places[item["institution_id"]],
                    "condition": item["condition"],
                    "declaration_status": "self_declared",
                }
                for item in row["educations"]
            ],
            "personal_verified": row["account_id"] in verified,
            "researcher_badges": badges[row["account_id"]],
        }
        for row in rows
    ]


def _own(account_id):
    row = profiles.get_own_profile(account_id=account_id)
    if row is None:
        raise Problem("NOT_FOUND")
    result = _with_catalog([row])[0]
    del result["account_id"]
    result["is_complete"] = True
    return result


def own_profile(session):
    authority = load_authority(session)
    authority.require(
        Action.PROFILE_SELF_MANAGE,
        owned(ResourceKind.PROFILE, account_id=authority.account_id),
    )
    return _own(authority.account_id)


def save_own_profile(session, **data):
    with transaction.atomic():
        authority = load_authority(session, lock=True)
        authority.require(
            Action.PROFILE_SELF_MANAGE,
            owned(ResourceKind.PROFILE, account_id=authority.account_id),
        )
        names = catalog.describe_disciplines(row["discipline_id"] for row in data["educations"])
        places = catalog.describe_institutions(row["institution_id"] for row in data["educations"])
        for index, row in enumerate(data["educations"]):
            for key, known in (("discipline_id", names), ("institution_id", places)):
                if row[key] not in known:
                    raise invalid(
                        f"educations[{index}].{key}", "not_found", "Elige una entrada del catálogo."
                    )
        profile_id, created = replace_profile(
            account_id=authority.account_id, data=data, now=authority.now()
        )
        authority.audit(
            "profiles.self.manage",
            "profiles.profile",
            profile_id,
            reason=AuditReason.CREATED if created else AuditReason.UPDATED,
            after=AuditState.ACTIVE,
        )
        return _own(authority.account_id)


def _directory(session, organization_id, action=Action.DIRECTORY_READ):
    authority = load_authority(session)
    authority.require(
        action, ResourceFacts(ResourceKind.DIRECTORY), organization_context(organization_id)
    )
    return authority


def search_directory(session, *, organization_id=None, researcher=None, page, page_size, **filters):
    _directory(session, organization_id)
    account_ids = None
    if researcher is not None:
        if not session.policy.has(Condition.RESEARCHER_FILTER):
            raise Problem("POLICY_NOT_CONFIGURED")
        _directory(session, organization_id, Action.DIRECTORY_RESEARCHER_FILTER)
        if researcher:
            account_ids = catalog.researcher_accounts()
    result = profiles.list_directory(
        account_ids=account_ids, page=page, page_size=page_size, **filters
    )
    rows = tuple(_with_catalog(result.results))
    return type(result)(result.count, result.page, result.page_size, rows)


def directory_profile(session, *, profile_id, organization_id=None):
    _directory(session, organization_id)
    row = profiles.get_directory_profile(profile_id=profile_id)
    if row is None:
        raise Problem("NOT_FOUND")
    return _with_catalog([row])[0]
