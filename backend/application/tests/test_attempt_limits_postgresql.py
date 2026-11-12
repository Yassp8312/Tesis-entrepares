"""Admisión real compartida y duradera; sin datos personales en la tabla técnica."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from queue import Queue
from threading import Barrier, Event
from time import monotonic
from uuid import uuid4

import pytest
from django.db import connection, connections, transaction
from django.utils import timezone

from modules.identity.commands import attempt_limits as owner
from modules.identity.contracts.attempt_limits import BucketCharge
from modules.identity.models import IdentityRateBucket

pytestmark = [pytest.mark.postgresql, pytest.mark.django_db(transaction=True)]


def key():
    return uuid4().hex + uuid4().hex


def charge(bucket, maximum=3):
    return owner.charge_attempts(charges=(BucketCharge(bucket, maximum, 60),))


def test_exact_budget_and_denials_do_not_extend_window():
    bucket = key()
    assert [charge(bucket).allowed for _ in range(5)] == [True, True, True, False, False]
    row = IdentityRateBucket.objects.get()
    assert row.used == 3
    expiry = row.expires_at
    denied = charge(bucket)
    row.refresh_from_db()
    assert not denied.allowed and 1 <= denied.retry_after <= 60
    assert row.used == 3 and row.expires_at == expiry
    assert {field.name for field in row._meta.fields} == {"key", "used", "expires_at"}


@pytest.mark.parametrize(
    "changes", [{"key": "synthetic@example.invalid"}, {"used": -1}, {"used": 1000001}]
)
def test_technical_table_constraints_reject_plain_subjects_or_invalid_counts(changes):
    from django.db import IntegrityError

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            IdentityRateBucket.objects.create(
                **{"key": key(), "used": 0, "expires_at": timezone.now(), **changes}
            )
    assert not IdentityRateBucket.objects.exists()


def test_domain_rollback_does_not_erase_attempt():
    bucket = key()
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            assert charge(bucket).allowed
            raise RuntimeError("Rollback sintético de la operación.")
    assert IdentityRateBucket.objects.get(key=bucket).used == 1


def test_expired_window_resets_from_database_time():
    bucket = key()
    charge(bucket, 1)
    IdentityRateBucket.objects.filter(key=bucket).update(
        expires_at=timezone.now() - timedelta(seconds=1)
    )
    assert charge(bucket, 1).allowed
    assert IdentityRateBucket.objects.get(key=bucket).used == 1


def test_phase_is_all_or_nothing_when_one_budget_is_exhausted():
    first, second = sorted((key(), key()))
    charge(second, 1)
    result = owner.charge_attempts(
        charges=(BucketCharge(first, 3, 60), BucketCharge(second, 1, 60))
    )
    assert not result.allowed
    assert not IdentityRateBucket.objects.filter(key=first).exists()
    assert IdentityRateBucket.objects.get(key=second).used == 1


def test_parallel_connections_cannot_overshoot_budget():
    bucket = key()
    barrier = Barrier(8)

    def worker():
        try:
            barrier.wait(10)
            return charge(bucket, 3).allowed
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: worker(), range(8)))
    assert sum(results) == 3 and IdentityRateBucket.objects.get(key=bucket).used == 3


def test_counter_write_fault_rolls_back_its_own_phase(monkeypatch):
    original = owner._reserve

    def fail(cursor, charges):
        original(cursor, charges)
        raise RuntimeError("Fallo sintético después de contabilizar.")

    monkeypatch.setattr(owner, "_reserve", fail)
    with pytest.raises(RuntimeError):
        charge(key())
    assert not IdentityRateBucket.objects.exists()


def test_cleanup_deletes_only_expired_grace_and_preserves_live_budget():
    live, expired = key(), key()
    charge(live)
    charge(expired)
    IdentityRateBucket.objects.filter(key=expired).update(
        expires_at=timezone.now() - timedelta(hours=2)
    )
    assert owner.prune_attempt_buckets(limit=1) == 1
    assert IdentityRateBucket.objects.get().key == live


def test_cleanup_cannot_remove_an_expired_bucket_while_a_new_attempt_reserves_it(monkeypatch):
    from django.db.backends.utils import CursorWrapper

    bucket = key()
    IdentityRateBucket.objects.create(
        key=bucket, used=3, expires_at=timezone.now() - timedelta(hours=2)
    )
    execute = CursorWrapper.execute
    cleanups = []

    def interleave(cursor, statement, params=None):
        result = execute(cursor, statement, params)
        if statement.startswith("INSERT INTO identity_rate_bucket"):
            # La reserva usa una conexión independiente. Otra conexión intenta
            # limpiar justo después de insertar/encontrar la fila, antes de leer
            # el resultado y de renovar su ventana. Debe omitir la fila bloqueada.
            cleanups.append(owner.prune_attempt_buckets(limit=1))
        return result

    monkeypatch.setattr(CursorWrapper, "execute", interleave)
    assert charge(bucket).allowed
    assert cleanups == [0]
    row = IdentityRateBucket.objects.get(key=bucket)
    assert row.used == 1 and row.expires_at > timezone.now()


def test_expiry_is_computed_after_waiting_for_the_bucket_lock():
    bucket = key()
    charge(bucket, 1)
    held, release = Event(), Event()
    pids = Queue()

    def first():
        try:
            with transaction.atomic():
                IdentityRateBucket.objects.select_for_update().get(key=bucket)
                held.set()
                assert release.wait(8)
                IdentityRateBucket.objects.filter(key=bucket).update(
                    expires_at=timezone.now() - timedelta(seconds=1)
                )
        finally:
            connections.close_all()

    original = owner._reserve

    def observed(cursor, charges):
        cursor.execute("SELECT pg_backend_pid()")
        pids.put(cursor.fetchone()[0])
        return original(cursor, charges)

    from unittest.mock import patch

    with patch.object(owner, "_reserve", observed):
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(first)
            assert held.wait(5)
            b = pool.submit(charge, bucket, 1)
            pid = pids.get(timeout=5)
            try:
                blockers = []
                deadline = monotonic() + 1.5
                while monotonic() < deadline:
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT pg_blocking_pids(%s)", [pid])
                        blockers = cursor.fetchone()[0]
                    if blockers:
                        break
                    Event().wait(0.005)
                assert blockers
            finally:
                release.set()
            a.result(timeout=8)
            assert b.result(timeout=8).allowed
    assert IdentityRateBucket.objects.get(key=bucket).used == 1


def test_distinct_http_processes_share_the_same_login_budget(tmp_path):
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path

    from application.tests.test_attempt_limits import SECRET

    root = Path(__file__).resolve().parents[3]
    worker = tmp_path / "synthetic_limit_worker.py"
    worker.write_text(
        """
import json, os, sys
try:
    import django
    django.setup()
    from django.db import connection
    from django.test import Client
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_database(), current_user, current_setting('cluster_name')")
        name, role, cluster = cursor.fetchone()
        assert name == 'test_entrepares' and role == 'entrepares_test'
        assert cluster == os.environ['POSTGRES_TEST_CLUSTER_NAME']
    body = json.loads(sys.stdin.read())
    browser=Client(enforce_csrf_checks=True)
    csrf=browser.get('/api/v1/auth/csrf/').json()['csrf_token']
    statuses=[browser.post('/api/v1/auth/login/',body,content_type='application/json',HTTP_X_CSRFTOKEN=csrf).status_code for _ in range(3)]
    print(json.dumps({'pid':os.getpid(),'statuses':statuses}))
except Exception as error:
    print(json.dumps({'error_type':type(error).__name__}))
    sys.exit(1)
""",
        encoding="utf-8",
    )
    environment = dict(os.environ)
    environment.update(
        DJANGO_SETTINGS_MODULE="config.settings.test",
        POSTGRES_TEST_DB="test_entrepares",
        PYTHONPATH=str(root / "backend"),
        IDENTITY_LIMITS_SECRET=SECRET,
        IDENTITY_LIMITS_OVERRIDES='{"login":[100,60,2,60]}',
        IDENTITY_TRUSTED_PROXY_NETWORKS="",
        PYTHONIOENCODING="utf-8",
    )
    body = json.dumps(
        {
            "email": "multiprocess-synthetic@example.invalid",
            "password": "incorrect-synthetic-password",
        }
    )

    def run_worker():
        result = subprocess.run(
            [sys.executable, str(worker)],
            input=body,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=environment,
            cwd=root,
            timeout=35,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        assert result.returncode == 0, result.stdout
        return json.loads(result.stdout)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: run_worker(), range(2)))
    assert len({result["pid"] for result in results}) == 2
    statuses = [status for result in results for status in result["statuses"]]
    assert statuses.count(403) == 2 and statuses.count(429) == 4
    assert sorted(IdentityRateBucket.objects.values_list("used", flat=True)) == [2, 6, 6]
