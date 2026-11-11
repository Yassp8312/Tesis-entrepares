"""Designaciones iniciales reales en la base efímera: permisos, atomicidad y CLI."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from io import StringIO
from queue import Queue
from threading import Event
from time import monotonic
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, connections, transaction
from django.test import Client

from application import bootstrap as service
from core.clock import FixedClock
from core.correlation import OperationContext
from modules.academics.models import AcademicScope, Institution, PersonalVerification
from modules.access.contracts import Scope, ScopeKind
from modules.access.contracts.bootstrap import BootstrapFailure
from modules.access.models import Capability, Grant
from modules.audit.models import AuditEvent
from modules.identity.models import Account

from .test_bootstrap import document, manifest, spec
from .test_password_reset import NOW, PASSWORD

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]


def context():
    return OperationContext.start(clock=FixedClock(NOW))


def make_source():
    operator = Account.objects.create_user("operator@example.invalid", PASSWORD)
    target = Account.objects.create_user("authority@example.invalid", PASSWORD)
    return operator, target, replace(spec(), operator_id=operator.pk, account_id=target.pk)


@pytest.fixture
def source():
    return make_source()


def apply(source, **kwargs):
    return service.bootstrap_authority(
        **{
            "authorization": source[2],
            "operator_password": PASSWORD,
            "operation": context(),
            **kwargs,
        }
    )


def snapshot():
    return tuple(
        tuple(model.objects.order_by("pk").values())
        for model in (
            Account,
            Institution,
            AcademicScope,
            PersonalVerification,
            Capability,
            Grant,
            AuditEvent,
        )
    )


def test_initial_designation_is_exact_without_technical_or_academic_privileges(source):
    before = list(Account.objects.order_by("pk").values())
    result = apply(source)
    grant = Grant.objects.get()
    assert result.created and result.grant_id == source[2].grant_id
    assert grant.account_id == source[1].pk and grant.granted_by_id == source[0].pk
    assert (
        grant.source == "bootstrap"
        and grant.parent_grant_id is None
        and grant.scope_kind == "global"
    )
    assert not Capability.objects.get().is_delegable and not PersonalVerification.objects.exists()
    assert list(Account.objects.order_by("pk").values()) == before
    audit = AuditEvent.objects.get()
    assert audit.actor_account_id == source[0].pk and audit.resource_id == grant.pk
    assert audit.after_state["authorization_id"] == str(source[2].evidence_id)
    assert audit.after_state["authorization_sha256"] == source[2].digest
    assert PASSWORD not in str(audit.__dict__) and source[0].email not in str(audit.__dict__)


def test_repeat_reuses_grant_and_records_authenticated_operator_without_refreshing_window(source):
    apply(source)
    grant_before = list(Grant.objects.values())
    result = apply(source)
    assert not result.created and list(Grant.objects.values()) == grant_before
    assert AuditEvent.objects.count() == 2
    assert (
        list(
            AuditEvent.objects.order_by("occurred_at", "id").values_list(
                "actor_account_id", flat=True
            )
        )
        == [source[0].pk] * 2
    )
    assert set(AuditEvent.objects.values_list("action_code", flat=True)) == {
        "access.bootstrap.create",
        "access.bootstrap.replay",
    }


def test_created_root_requires_explicit_trust_before_recovery_review(source):
    from application.identity.recovery import review_queue
    from modules.identity.contracts.recovery import PROCEDURE, RecoveryFailure, RecoveryProtocol

    apply(source)
    with pytest.raises(RecoveryFailure):
        review_queue(
            reviewer_id=source[1].pk, protocol=RecoveryProtocol(PROCEDURE), operation=context()
        )
    page = review_queue(
        reviewer_id=source[1].pk,
        protocol=RecoveryProtocol(PROCEDURE, frozenset({source[2].grant_id})),
        operation=context(),
    )
    assert page.count == 0 and not PersonalVerification.objects.exists()


@pytest.mark.parametrize(
    "mode",
    [
        "wrong-password",
        "blank-password",
        "inactive-operator",
        "inactive-target",
        "missing-operator",
        "missing-target",
        "future",
        "expired",
    ],
)
def test_ineligible_request_never_creates_capability_or_grant(source, mode):
    password, value = PASSWORD, source[2]
    if mode == "wrong-password":
        password = "wrong-synthetic"
    if mode == "blank-password":
        password = ""
    if mode == "inactive-operator":
        Account.objects.filter(pk=source[0].pk).update(is_active=False)
    if mode == "inactive-target":
        Account.objects.filter(pk=source[1].pk).update(is_active=False)
    if mode == "missing-operator":
        value = replace(value, operator_id=uuid4())
    if mode == "missing-target":
        value = replace(value, account_id=uuid4())
    if mode == "future":
        value = replace(value, valid_from=NOW + timedelta(seconds=1))
    if mode == "expired":
        value = replace(value, valid_until=NOW)
    before = snapshot()
    with pytest.raises(BootstrapFailure):
        apply(source, authorization=value, operator_password=password)
    assert snapshot() == before


@pytest.mark.parametrize(
    "mode", ["unbacked-existing", "changed-evidence", "ended", "different-id", "delegable-catalog"]
)
def test_replay_cannot_rewrite_provenance_reopen_or_broaden_grant(source, mode):
    apply(source)
    value = source[2]
    if mode == "unbacked-existing":
        AuditEvent.objects.all().delete()
    if mode == "changed-evidence":
        value = replace(value, evidence_id=uuid4(), digest="b" * 64)
    if mode == "ended":
        Grant.objects.update(ended_at=NOW, ended_by=source[0], end_reason="Retirada sintética")
    if mode == "different-id":
        value = replace(value, grant_id=uuid4())
    if mode == "delegable-catalog":
        Capability.objects.update(is_delegable=True)
    before = snapshot()
    with pytest.raises(BootstrapFailure) as error:
        apply(source, authorization=value)
    assert error.value.code == "state" and snapshot() == before


@pytest.mark.parametrize("mode", ["valid", "missing", "declared", "cycle"])
def test_academic_scope_requires_curated_institution_and_complete_acyclic_chain(source, mode):
    institution = Institution.objects.create(
        name="Institución sintética",
        kind="university",
        origin="declared" if mode == "declared" else "curated",
    )
    parent = AcademicScope.objects.create(
        institution=institution, name="Raíz sintética", kind="institution"
    )
    child = AcademicScope.objects.create(
        institution=institution, parent=parent, name="Facultad sintética", kind="faculty"
    )
    if mode == "cycle":
        AcademicScope.objects.filter(pk=parent.pk).update(parent=child)
    value = replace(
        source[2],
        capability_code="academics.verification.review",
        scope=Scope(ScopeKind.ACADEMIC, uuid4() if mode == "missing" else child.pk),
    )
    if mode == "valid":
        apply(source, authorization=value)
        assert Grant.objects.get().academic_scope_id == child.pk
        assert AuditEvent.objects.get().academic_scope_id == child.pk
        assert not PersonalVerification.objects.exists()
    else:
        before = snapshot()
        with pytest.raises(BootstrapFailure) as error:
            apply(source, authorization=value)
        assert error.value.code == "scope" and snapshot() == before


@pytest.mark.parametrize("point", ["grant", "audit", "outer"])
def test_failures_after_write_or_outer_rollback_revert_every_owner(source, monkeypatch, point):
    before = snapshot()
    if point != "outer":
        name = "create_bootstrap_grant" if point == "grant" else "append_event"
        original = getattr(service, name)

        def failing(**kwargs):
            original(**kwargs)
            raise RuntimeError("Fallo sintético después de escribir.")

        monkeypatch.setattr(service, name, failing)
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            apply(source)
            if point == "outer":
                raise RuntimeError("Rollback exterior sintético.")
    assert snapshot() == before


def test_expiry_during_password_check_rolls_back_any_designation(source, monkeypatch):
    class Clock:
        instant = NOW

        def now(self):
            return self.instant

    clock = Clock()
    original = service.authenticate_bootstrap_operator

    def slow_check(**kwargs):
        result = original(**kwargs)
        clock.instant = source[2].valid_until
        return result

    monkeypatch.setattr(service, "authenticate_bootstrap_operator", slow_check)
    before = snapshot()
    with pytest.raises(BootstrapFailure):
        apply(source, operation=OperationContext.start(clock=clock))
    assert snapshot() == before


def test_cli_selects_pinned_authorization_prompts_privately_and_emits_no_identity(
    source, settings, tmp_path, monkeypatch
):
    manifest(settings, tmp_path, document(source[2]))
    from modules.access.management.commands import bootstrap_authority as cli

    class ContextFactory:
        @staticmethod
        def start():
            return context()

    monkeypatch.setattr(cli, "getpass", lambda prompt: PASSWORD)
    monkeypatch.setattr(cli, "OperationContext", ContextFactory)
    output = StringIO()
    call_command("bootstrap_authority", authorization_id=source[2].grant_id, stdout=output)
    call_command("bootstrap_authority", authorization_id=source[2].grant_id, stdout=output)
    assert Grant.objects.count() == 1 and AuditEvent.objects.count() == 2
    assert PASSWORD not in output.getvalue() and source[0].email not in output.getvalue()


def test_unconfigured_cli_fails_before_password_prompt_or_database_write(settings, monkeypatch):
    settings.INITIAL_AUTHORITY_MANIFEST = ""
    settings.INITIAL_AUTHORITY_SHA256 = ""

    def unexpected(prompt):
        raise AssertionError("No debe pedir contraseña sin autorización.")

    monkeypatch.setattr(
        "modules.access.management.commands.bootstrap_authority.getpass", unexpected
    )
    with pytest.raises(CommandError):
        call_command("bootstrap_authority", authorization_id=uuid4(), stdout=StringIO())
    assert not Grant.objects.exists() and not AuditEvent.objects.exists()


def test_no_initial_authority_http_endpoint_or_implicit_superuser(source):
    browser = Client()
    Account.objects.filter(pk=source[0].pk).update(is_staff=True, is_superuser=True)
    browser.force_login(source[0])
    for path in (
        "/api/v1/bootstrap/",
        "/api/v1/administration/bootstrap/",
        "/api/v1/authority-initialization/",
    ):
        assert browser.get(path).status_code == 404
    assert not Grant.objects.exists() and not PersonalVerification.objects.exists()


@pytest.mark.parametrize(
    "mode",
    [
        "same",
        "first-rollback",
        "different-id",
        "inactive-target",
        "changed-password",
        "expired-wait",
        "scope-withdrawn",
    ],
)
def test_real_locks_serialize_bootstrap_and_reread_credentials_scope_and_period(source, mode):
    held, release = Event(), Event()
    pids = Queue()

    class Clock:
        instant = NOW

        def now(self):
            return self.instant

    clock = Clock()
    value = source[2]
    institution = None
    if mode == "scope-withdrawn":
        institution = Institution.objects.create(
            name="Institución sintética", kind="university", origin="curated"
        )
        scope = AcademicScope.objects.create(
            name="Ámbito sintético", kind="institution", institution=institution
        )
        value = replace(
            value,
            capability_code="academics.verification.review",
            scope=Scope(ScopeKind.ACADEMIC, scope.pk),
        )

    def session():
        with connection.cursor() as cursor:
            cursor.execute("SET lock_timeout='12s'")
            cursor.execute("SET statement_timeout='20s'")
            cursor.execute("SELECT pg_backend_pid()")
            return cursor.fetchone()[0]

    def first():
        try:
            try:
                with transaction.atomic():
                    pid = session()
                    if mode in ("same", "first-rollback", "different-id"):
                        apply(source)
                    elif mode == "scope-withdrawn":
                        Institution.objects.select_for_update().get(pk=institution.pk)
                        Institution.objects.filter(pk=institution.pk).update(origin="declared")
                    else:
                        Account.objects.select_for_update().get(
                            pk=source[0].pk if mode != "inactive-target" else source[1].pk
                        )
                        if mode == "inactive-target":
                            Account.objects.filter(pk=source[1].pk).update(is_active=False)
                        if mode == "changed-password":
                            from django.contrib.auth.hashers import make_password

                            Account.objects.filter(pk=source[0].pk).update(
                                password=make_password("Changed#Synthetic-Secret71")
                            )
                    held.set()
                    assert release.wait(10)
                    if mode == "first-rollback":
                        raise RuntimeError("Rollback sintético.")
                return pid
            except RuntimeError:
                return pid
        finally:
            connections.close_all()

    def second():
        try:
            assert held.wait(8)
            pids.put(session())
            try:
                result = apply(
                    source,
                    authorization=replace(value, grant_id=uuid4())
                    if mode == "different-id"
                    else value,
                    operation=OperationContext.start(clock=clock),
                )
                return "created" if result.created else "existing"
            except BootstrapFailure:
                return "rejected"
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(first), pool.submit(second)
        pid = pids.get(timeout=10)
        try:
            blockers = []
            deadline = monotonic() + 8
            while monotonic() < deadline:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_blocking_pids(%s)", [pid])
                    blockers = cursor.fetchone()[0]
                if blockers:
                    break
                Event().wait(0.01)
            assert blockers
            if mode == "expired-wait":
                clock.instant = value.valid_until
        finally:
            release.set()
        assert a.result(timeout=15) != pid
        assert b.result(timeout=15) == {"same": "existing", "first-rollback": "created"}.get(
            mode, "rejected"
        )
    assert Grant.objects.count() == (1 if mode in ("same", "first-rollback", "different-id") else 0)


@pytest.mark.parametrize("mode", ["unknown-id", "unsafe-prompt", "internal-error"])
def test_cli_failures_never_print_private_values_or_grant_implicitly(
    source, settings, tmp_path, monkeypatch, mode
):
    from getpass import GetPassWarning

    from modules.access.management.commands import bootstrap_authority as cli

    manifest(settings, tmp_path, document(source[2]))

    def fail(prompt):
        raise GetPassWarning("synthetic-private-echo-warning")

    monkeypatch.setattr(
        cli, "getpass", fail if mode == "unsafe-prompt" else lambda prompt: PASSWORD
    )
    if mode == "internal-error":

        def broken(**kwargs):
            raise RuntimeError(PASSWORD + source[0].email)

        monkeypatch.setattr(cli, "bootstrap_authority", broken)
    output = StringIO()
    before = snapshot()
    with pytest.raises(CommandError) as error:
        call_command(
            "bootstrap_authority",
            authorization_id=uuid4() if mode == "unknown-id" else source[2].grant_id,
            stdout=output,
        )
    text = str(error.value) + output.getvalue()
    assert PASSWORD not in text and source[0].email not in text
    assert snapshot() == before


def test_native_operator_rehash_is_rolled_back_if_audit_fails(source, settings, monkeypatch):
    from django.contrib.auth.hashers import make_password

    settings.PASSWORD_HASHERS = [
        "django.contrib.auth.hashers.PBKDF2PasswordHasher",
        "django.contrib.auth.hashers.MD5PasswordHasher",
    ]
    Account.objects.filter(pk=source[0].pk).update(password=make_password(PASSWORD, hasher="md5"))
    before = snapshot()

    def fail(**kwargs):
        raise RuntimeError("Fallo sintético de auditoría.")

    with monkeypatch.context() as patch:
        patch.setattr(service, "append_event", fail)
        with pytest.raises(RuntimeError):
            apply(source)
    assert snapshot() == before
    apply(source)
    source[0].refresh_from_db()
    assert source[0].password.startswith("pbkdf2_sha256$")
    assert source[0].check_password(PASSWORD)


def test_disjoint_designations_share_first_catalog_insert_without_duplicates(source):
    second_operator = Account.objects.create_user("second-operator@example.invalid", PASSWORD)
    second_account = Account.objects.create_user("second-authority@example.invalid", PASSWORD)
    second_spec = replace(spec(), operator_id=second_operator.pk, account_id=second_account.pk)
    held, release = Event(), Event()
    pids = Queue()

    def session():
        with connection.cursor() as cursor:
            cursor.execute("SET lock_timeout='12s'")
            cursor.execute("SET statement_timeout='20s'")
            cursor.execute("SELECT pg_backend_pid()")
            return cursor.fetchone()[0]

    def first():
        try:
            with transaction.atomic():
                pid = session()
                result = apply(source)
                held.set()
                assert release.wait(10)
            return pid, result
        finally:
            connections.close_all()

    def second():
        try:
            assert held.wait(8)
            pids.put(session())
            return apply(source, authorization=second_spec)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(first), pool.submit(second)
        pid = pids.get(timeout=10)
        try:
            blockers = []
            deadline = monotonic() + 8
            while monotonic() < deadline:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_blocking_pids(%s)", [pid])
                    blockers = cursor.fetchone()[0]
                if blockers:
                    break
                Event().wait(0.01)
            assert blockers
        finally:
            release.set()
        first_pid, first_result = a.result(timeout=15)
        assert first_pid != pid and first_result.created and b.result(timeout=15).created
    assert Capability.objects.count() == 1 and Grant.objects.count() == 2
    assert AuditEvent.objects.count() == 2
