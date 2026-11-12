"""Admisión compartida y duradera, independiente de la transacción de identidad."""

from datetime import timedelta
from math import ceil

import psycopg
from django.db import DatabaseError, connection

from modules.identity.contracts.attempt_limits import (
    AttemptAdmission,
    AttemptLimitsUnavailable,
    BucketCharge,
)


class _Denied(Exception):
    def __init__(self, retry_after):
        self.retry_after = retry_after


def _reserve(cursor, charges):
    rows = []
    for charge in charges:
        cursor.execute(
            "INSERT INTO identity_rate_bucket (key, used, expires_at) VALUES (%s, 0, clock_timestamp()) ON CONFLICT (key) DO UPDATE SET key=EXCLUDED.key RETURNING used, expires_at",
            [charge.key],
        )
        # El upsert mantiene el bloqueo también si la fila ya existía. Separar
        # DO NOTHING de SELECT FOR UPDATE permitiría que la limpieza la borrase
        # entre ambas sentencias. No cambia el recuento hasta validar toda la fase.
        used, expiry = cursor.fetchone()
        rows.append((charge, used, expiry))
    # Una sola hora de BD, DESPUÉS de esperar todas las anclas de esta fase.
    cursor.execute("SELECT clock_timestamp()")
    now = cursor.fetchone()[0]
    waits = [
        max(1, ceil((expiry - now).total_seconds()))
        for charge, used, expiry in rows
        if expiry > now and used >= charge.maximum
    ]
    if waits:
        raise _Denied(max(waits))
    for charge, used, expiry in rows:
        if expiry <= now:
            used, expiry = 0, now + timedelta(seconds=charge.seconds)
        cursor.execute(
            "UPDATE identity_rate_bucket SET used=%s, expires_at=%s WHERE key=%s",
            [used + 1, expiry, charge.key],
        )


def charge_attempts(*, charges):
    if (
        type(charges) is not tuple
        or not charges
        or any(type(row) is not BucketCharge for row in charges)
    ):
        raise TypeError("Se requieren cargos técnicos internos.")
    for row in charges:
        row.__post_init__()
    if len({row.key for row in charges}) != len(charges):
        raise ValueError("No se admite una referencia repetida en la fase.")
    if connection.vendor != "postgresql":
        raise AttemptLimitsUnavailable()
    independent = connection.copy(alias="identity_attempt_admission")
    try:
        independent.ensure_connection()
        # Conexión nueva en autocommit; el bloque nativo posee su transacción.
        # Nunca usa atomic(default), que puede revertirse al fallar el login.
        with independent.connection.transaction():
            with independent.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('lock_timeout', '2s', true), set_config('statement_timeout', '4s', true)"
                )
                _reserve(cursor, tuple(sorted(charges, key=lambda row: row.key)))
        return AttemptAdmission(True)
    except _Denied as denied:
        return AttemptAdmission(False, denied.retry_after)
    except (DatabaseError, psycopg.Error):
        raise AttemptLimitsUnavailable() from None
    finally:
        independent.close()


def prune_attempt_buckets(*, limit=1000):
    if type(limit) is not int or not 1 <= limit <= 10000:
        raise ValueError("El lote de limpieza no es válido.")
    with connection.cursor() as cursor:
        cursor.execute(
            "DELETE FROM identity_rate_bucket WHERE key IN (SELECT key FROM identity_rate_bucket WHERE expires_at < clock_timestamp() - interval '1 hour' ORDER BY expires_at, key LIMIT %s FOR UPDATE SKIP LOCKED)",
            [limit],
        )
        return cursor.rowcount
