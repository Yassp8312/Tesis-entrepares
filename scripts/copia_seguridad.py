"""Copia, comprueba y restaura PostgreSQL con sus herramientas propias.

  crear      --destino CARPETA        copia comprimida y manifiesto con huella y recuentos
  comprobar  --copia ARCHIVO.dump     la restaura en una base efímera, la contrasta y la elimina
  restaurar  --copia ARCHIVO.dump --base NOMBRE   solo sobre una base existente y vacía

Usa POSTGRES_HOST/PORT/DB/USER/PASSWORD. `comprobar` necesita además una cuenta que pueda crear
bases: RESTORE_USER y RESTORE_PASSWORD (o las POSTGRES_TEST_* de desarrollo). PG_BIN indica la
carpeta de pg_dump/pg_restore cuando no están en PATH. La copia contiene datos personales:
guardarla cifrada y fuera del repositorio.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]


def fail(message):
    raise SystemExit(message)


def tool(name):
    folder = os.environ.get("PG_BIN")
    found = shutil.which(name, path=folder) if folder else shutil.which(name)
    return found or fail(f"No se encontró {name}. Indica su carpeta con PG_BIN.")


def server(*, restore=False):
    env = os.environ
    user, password = env.get("POSTGRES_USER"), env.get("POSTGRES_PASSWORD")
    if restore:
        user = env.get("RESTORE_USER") or env.get("POSTGRES_TEST_USER") or user
        password = env.get("RESTORE_PASSWORD") or env.get("POSTGRES_TEST_PASSWORD") or password
    if not user or not password:
        fail("Faltan las credenciales de PostgreSQL en el entorno.")
    return {
        "host": env.get("POSTGRES_HOST", "127.0.0.1"),
        "port": env.get("POSTGRES_PORT", "5432"),
        "user": user,
        "password": password,
    }


def run(command, target, database):
    # La contraseña viaja por el entorno del proceso, nunca en la línea de comandos.
    env = {
        **os.environ,
        "PGHOST": target["host"],
        "PGPORT": target["port"],
        "PGUSER": target["user"],
        "PGPASSWORD": target["password"],
        "PGDATABASE": database,
    }
    result = subprocess.run(command, env=env, capture_output=True, text=True)
    if result.returncode:
        fail(f"Falló {Path(command[0]).name}: {result.stderr.strip()[-500:]}")


def counts(target, database):
    with psycopg.connect(**target, dbname=database) as connection:
        connection.read_only = True
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1"
            )
        ]
        return {
            name: connection.execute(
                sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(name))
            ).fetchone()[0]
            for name in tables
        }


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def manifest_of(copy):
    manifest = copy.with_suffix(".json")
    if not copy.is_file() or not manifest.is_file():
        fail("Falta la copia o su manifiesto.")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if digest(copy) != data["sha256"]:
        fail("La copia no coincide con su huella: no se restaura.")
    return data


def create(folder):
    folder = folder.resolve()
    if folder.is_relative_to(ROOT):
        fail("La copia contiene datos personales y no se guarda dentro del repositorio.")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    target, database = server(), os.environ.get("POSTGRES_DB") or fail("Falta POSTGRES_DB.")
    moment = datetime.now(UTC)
    pg_dump = tool("pg_dump")
    copy = folder / f"entrepares-{moment:%Y%m%dT%H%M%SZ}.dump"
    os.close(os.open(copy, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    before = counts(target, database)
    try:
        run(
            [pg_dump, "--format=custom", "--no-owner", "--no-privileges", f"--file={copy}"],
            target,
            database,
        )
    except SystemExit:
        copy.unlink(missing_ok=True)
        raise
    stable = counts(target, database) == before
    data = {
        "created_at": moment.isoformat(),
        "bytes": copy.stat().st_size,
        "sha256": digest(copy),
        # Con escrituras simultáneas el recuento es orientativo; la copia sí es coherente.
        "counts_exact": stable,
        "counts": before,
    }
    copy.with_suffix(".json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    return {"copy": str(copy), "bytes": data["bytes"], "tables": len(before)}


def load(copy, target, database):
    run(
        [
            tool("pg_restore"),
            "--exit-on-error",
            "--single-transaction",
            "--no-owner",
            "--no-privileges",
            f"--dbname={database}",
            str(copy),
        ],
        target,
        database,
    )


def verify(copy):
    data, target = manifest_of(copy), server(restore=True)
    database = f"entrepares_restauracion_{uuid4().hex[:12]}"
    started = datetime.now(UTC)
    with psycopg.connect(**target, dbname="postgres", autocommit=True) as admin:
        admin.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(database))
        )
        try:
            load(copy, target, database)
            restored = counts(target, database)
            seconds = (datetime.now(UTC) - started).total_seconds()
        finally:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))
    if set(restored) != set(data["counts"]):
        fail("La restauración no contiene las mismas tablas.")
    different = sorted(name for name in restored if restored[name] != data["counts"][name])
    if different and data["counts_exact"]:
        fail(f"Recuentos distintos en: {', '.join(different)}")
    return {
        "restored_tables": len(restored),
        "rows": sum(restored.values()),
        "different_counts": different,
        "seconds": round(seconds, 2),
    }


def restore(copy, database):
    manifest_of(copy)
    target = server()
    if counts(target, database):
        fail("La base de destino no está vacía. No se sobrescribe ningún dato.")
    load(copy, target, database)
    return {"restored_tables": len(counts(target, database)), "database": database}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("crear").add_argument("--destino", type=Path, required=True)
    actions.add_parser("comprobar").add_argument("--copia", type=Path, required=True)
    into = actions.add_parser("restaurar")
    into.add_argument("--copia", type=Path, required=True)
    into.add_argument("--base", required=True)
    args = parser.parse_args()
    result = {
        "crear": lambda: create(args.destino),
        "comprobar": lambda: verify(args.copia),
        "restaurar": lambda: restore(args.copia, args.base),
    }[args.action]()
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
