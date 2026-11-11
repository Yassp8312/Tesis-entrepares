"""SYS03: registro cerrado, referencias explícitas y procedencia mínima en auditoría."""

import hashlib
import json
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest

from config.bootstrap import LIMIT, load_bootstrap_authorizations
from modules.access.contracts import Scope, ScopeKind
from modules.access.contracts.bootstrap import BootstrapAuthorization, BootstrapFailure
from modules.audit.contracts import AuditProjection

from .test_password_reset import NOW


def spec():
    return BootstrapAuthorization(
        uuid4(),
        uuid4(),
        uuid4(),
        "identity.recovery.review",
        Scope(),
        NOW - timedelta(days=1),
        NOW + timedelta(days=1),
        uuid4(),
        uuid4(),
        "a" * 64,
    )


def document(authorization=None):
    value = authorization or spec()
    return {
        "schema": 1,
        "authorizations": [
            {
                "grant_id": str(value.grant_id),
                "operator_id": str(value.operator_id),
                "account_id": str(value.account_id),
                "capability_code": value.capability_code,
                "scope_kind": value.scope.kind.value,
                "scope_id": str(value.scope.reference_id) if value.scope.reference_id else None,
                "valid_from": value.valid_from.isoformat(),
                "valid_until": value.valid_until.isoformat() if value.valid_until else None,
                "procedure_id": str(value.procedure_id),
                "evidence_id": str(value.evidence_id),
            }
        ],
    }


def manifest(settings, tmp_path, value=None, raw=None):
    path = tmp_path / "synthetic-authority.json"
    content = raw if raw is not None else json.dumps(value or document()).encode("utf-8")
    path.write_bytes(content)
    settings.INITIAL_AUTHORITY_MANIFEST = str(path)
    settings.INITIAL_AUTHORITY_SHA256 = hashlib.sha256(content).hexdigest()
    return path


def test_manifest_is_pinned_and_entry_digest_is_stable_under_formatting(settings, tmp_path):
    data = document()
    manifest(settings, tmp_path, data)
    first = load_bootstrap_authorizations()[0]
    manifest(settings, tmp_path, raw=json.dumps(data, indent=4).encode("utf-8"))
    assert load_bootstrap_authorizations()[0] == first
    assert first.digest != "a" * 64
    assert first.digest not in repr(first)


@pytest.mark.parametrize(
    "mode",
    [
        "empty-path",
        "relative-path",
        "empty-pin",
        "bad-pin",
        "changed-bytes",
        "missing-file",
        "too-large",
        "non-utf8",
        "duplicate-json-key",
        "bad-json",
    ],
)
def test_invalid_or_unpinned_manifest_cannot_supply_authority(settings, tmp_path, mode):
    path = manifest(settings, tmp_path)
    if mode == "empty-path":
        settings.INITIAL_AUTHORITY_MANIFEST = ""
    if mode == "relative-path":
        settings.INITIAL_AUTHORITY_MANIFEST = "relative.json"
    if mode == "empty-pin":
        settings.INITIAL_AUTHORITY_SHA256 = ""
    if mode == "bad-pin":
        settings.INITIAL_AUTHORITY_SHA256 = "b" * 64
    if mode == "changed-bytes":
        path.write_bytes(path.read_bytes() + b" ")
    if mode == "missing-file":
        path.unlink()
    if mode == "too-large":
        manifest(settings, tmp_path, raw=b" " * (LIMIT + 1))
    if mode == "non-utf8":
        manifest(settings, tmp_path, raw=b"\xff")
    if mode == "duplicate-json-key":
        manifest(settings, tmp_path, raw=b'{"schema":1,"schema":1,"authorizations":[]}')
    if mode == "bad-json":
        manifest(settings, tmp_path, raw=b"{")
    with pytest.raises(BootstrapFailure) as error:
        load_bootstrap_authorizations()
    assert error.value.code == "configuration" and str(path) not in str(error.value)


@pytest.mark.parametrize(
    "field,value",
    [
        ("operator_id", "missing"),
        ("operator_id", True),
        ("operator_id", "AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA"),
        ("account_id", "00000000-0000-0000-0000-000000000000"),
        ("scope_kind", "organization"),
        ("scope_id", str(uuid4())),
        ("valid_from", "2026-11-11T12:00:00"),
        ("valid_until", "2020-01-01T00:00:00+00:00"),
        ("procedure_id", ""),
        ("evidence_id", "private@invalid.example"),
        ("capability_code", "is_superuser"),
        ("capability_code", "directory.read"),
    ],
)
def test_manifest_rejects_ambiguous_authority_or_invalid_scope_and_period(
    settings, tmp_path, field, value
):
    data = document()
    data["authorizations"][0][field] = value
    manifest(settings, tmp_path, data)
    with pytest.raises(BootstrapFailure):
        load_bootstrap_authorizations()


@pytest.mark.parametrize(
    "mode",
    [
        "missing-evidence",
        "extra-password",
        "schema-boolean",
        "duplicate-id",
        "duplicate-position",
        "empty",
        "extra-top-level",
    ],
)
def test_registry_is_closed_and_nonambiguous(settings, tmp_path, mode):
    data = document()
    if mode == "missing-evidence":
        del data["authorizations"][0]["evidence_id"]
    if mode == "extra-password":
        data["authorizations"][0]["password"] = "synthetic-secret"
    if mode == "schema-boolean":
        data["schema"] = True
    if mode == "duplicate-id":
        data["authorizations"].append(dict(data["authorizations"][0]))
    if mode == "duplicate-position":
        data["authorizations"].append({**data["authorizations"][0], "grant_id": str(uuid4())})
    if mode == "empty":
        data["authorizations"] = []
    if mode == "extra-top-level":
        data["is_staff"] = True
    manifest(settings, tmp_path, data)
    with pytest.raises(BootstrapFailure):
        load_bootstrap_authorizations()


def test_academic_permissions_have_explicit_scope_and_end_can_be_open(settings, tmp_path):
    value = replace(
        spec(),
        capability_code="academics.verification.review",
        scope=Scope(ScopeKind.ACADEMIC, uuid4()),
        valid_until=None,
    )
    manifest(settings, tmp_path, document(value))
    parsed = load_bootstrap_authorizations()[0]
    assert parsed.scope == value.scope and parsed.valid_until is None
    with pytest.raises(BootstrapFailure):
        replace(value, capability_code="identity.recovery.review")


@pytest.mark.parametrize(
    "changes",
    [
        {"authorization_id": uuid4()},
        {"authorization_sha256": "a" * 64},
        {"authorization_id": "not-a-uuid", "authorization_sha256": "a" * 64},
        {"authorization_id": uuid4(), "authorization_sha256": "private-data"},
        {"authorization_id": uuid4(), "authorization_sha256": True},
    ],
)
def test_audit_provenance_only_accepts_paired_typed_reference_and_digest(changes):
    with pytest.raises((ValueError, TypeError)):
        AuditProjection(**changes)


def test_audit_adds_only_minimum_provenance_without_changing_old_projection():
    reference = uuid4()
    assert AuditProjection().to_dict() == {}
    assert AuditProjection(authorization_id=reference, authorization_sha256="a" * 64).to_dict() == {
        "authorization_id": str(reference),
        "authorization_sha256": "a" * 64,
    }
