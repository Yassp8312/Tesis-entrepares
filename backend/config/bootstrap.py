"""Registro privado fijado por SHA256; ningún dato de autoridad llega por HTTP."""

import hashlib
import hmac
import json
import re
from datetime import datetime
from pathlib import Path
from uuid import UUID

from django.conf import settings

from modules.access.contracts import Scope, ScopeKind
from modules.access.contracts.bootstrap import BootstrapAuthorization, BootstrapFailure

LIMIT = 131072
ENTRY_KEYS = frozenset(
    {
        "grant_id",
        "operator_id",
        "account_id",
        "capability_code",
        "scope_kind",
        "scope_id",
        "valid_from",
        "valid_until",
        "procedure_id",
        "evidence_id",
    }
)


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _uuid(value):
    if type(value) is not str:
        raise ValueError
    result = UUID(value)
    if str(result) != value or result.int == 0:
        raise ValueError
    return result


def _date(value):
    if type(value) is not str:
        raise ValueError
    return datetime.fromisoformat(value)


def load_bootstrap_authorizations():
    try:
        path, expected = settings.INITIAL_AUTHORITY_MANIFEST, settings.INITIAL_AUTHORITY_SHA256
        if type(path) is not str or not path or type(expected) is not str:
            raise ValueError
        source = Path(path)
        if (
            not source.is_absolute()
            or source.is_symlink()
            or re.fullmatch(r"[0-9a-f]{64}", expected) is None
        ):
            raise ValueError
        with source.open("rb") as stream:
            raw = stream.read(LIMIT + 1)
        if len(raw) > LIMIT or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), expected):
            raise ValueError
        document = json.loads(raw.decode("utf-8"), object_pairs_hook=_object)
        if (
            type(document) is not dict
            or set(document) != {"schema", "authorizations"}
            or type(document["schema"]) is not int
            or document["schema"] != 1
        ):
            raise ValueError
        entries = document["authorizations"]
        if type(entries) is not list or not 1 <= len(entries) <= 100:
            raise ValueError
        result = []
        for entry in entries:
            if type(entry) is not dict or set(entry) != ENTRY_KEYS:
                raise ValueError
            scope = Scope(
                ScopeKind(entry["scope_kind"]),
                _uuid(entry["scope_id"]) if entry["scope_id"] is not None else None,
            )
            canonical = json.dumps(
                entry, ensure_ascii=True, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
            result.append(
                BootstrapAuthorization(
                    _uuid(entry["grant_id"]),
                    _uuid(entry["operator_id"]),
                    _uuid(entry["account_id"]),
                    entry["capability_code"],
                    scope,
                    _date(entry["valid_from"]),
                    _date(entry["valid_until"]) if entry["valid_until"] is not None else None,
                    _uuid(entry["procedure_id"]),
                    _uuid(entry["evidence_id"]),
                    hashlib.sha256(canonical).hexdigest(),
                )
            )
        if len({entry.grant_id for entry in result}) != len(result):
            raise ValueError
        positions = {(entry.account_id, entry.capability_code, entry.scope) for entry in result}
        if len(positions) != len(result):
            raise ValueError
        return tuple(result)
    except (OSError, UnicodeError, ValueError, TypeError, AttributeError, RecursionError):
        raise BootstrapFailure("configuration") from None
