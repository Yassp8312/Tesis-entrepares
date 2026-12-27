"""Titularidad y proyección compartidas por oportunidades y divulgación."""

from application.authority import load_authority, organization_context, owned
from core.problems import Problem
from modules.organizations.selectors.records import verified_names


def content_authority(session, action, kind, *, organization_id=None, lock=False):
    """Autoriza sobre el contexto elegido; no cae al contexto personal en silencio."""
    authority = load_authority(session, lock=lock)
    authority.require(
        action,
        owned(kind, account_id=authority.account_id, organization_id=organization_id),
        organization_context(organization_id),
    )
    return authority


def ensure_owner(row, authority, organization_id):
    if (
        row is None
        or row["owner_organization_id"] != organization_id
        or (organization_id is None and row["owner_account_id"] != authority.account_id)
    ):
        raise Problem("NOT_FOUND")
    return row


def project(rows, *, highlighted, managed):
    """Sustituye la titularidad interna por la pública; nunca expone la cuenta a terceros."""
    rows = list(rows)
    names = verified_names(
        row["owner_organization_id"] for row in rows if row["owner_organization_id"]
    )
    result = []
    for row in rows:
        organization_id = row["owner_organization_id"]
        item = {
            **row,
            "owner": {
                "kind": "organization",
                "organization_id": organization_id,
                "name": names[organization_id],
            }
            if organization_id
            else {"kind": "personal"},
            "is_highlighted": row["id"] in highlighted,
        }
        if not managed:
            del item["owner_organization_id"]
        result.append(item)
    return tuple(result)
