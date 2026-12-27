"""Mide las consultas principales por HTTP con volumen sintético en una base efímera.

Crea una base nueva en el cluster de pruebas, la llena, arranca Gunicorn, mide y elimina todo.
El informe describe esta máquina y este volumen; no acredita la red ni el servidor del piloto.
Requiere Linux y las variables POSTGRES_TEST_*.
"""

import argparse
import http.cookiejar
import json
import os
import platform
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}/api/v1/"
WORDS = ("datos", "salud", "energía", "diseño", "suelos", "robótica", "historia", "agua")


def fill(people, opportunities, publications, password):
    from django.db import connection
    from django.utils import timezone

    from modules.academics.models import (
        AcademicScope,
        Discipline,
        Institution,
        PersonalVerification,
    )
    from modules.identity.models import Account
    from modules.opportunities.models import Need, Opportunity, OpportunityContact
    from modules.profiles.models import Contact, Education, Profile
    from modules.publications.models import Publication

    now = timezone.now()
    places = Institution.objects.bulk_create(
        Institution(name=f"Institución {i}", kind="university", origin="curated") for i in range(30)
    )
    careers = Discipline.objects.bulk_create(
        Discipline(name=f"Disciplina {i}", origin="curated") for i in range(80)
    )
    first = Account.objects.create_user(email="medicion@example.invalid", password=password)
    accounts = [
        first,
        *Account.objects.bulk_create(
            [Account(email=f"p{i}@example.invalid", password="!") for i in range(people)], 2000
        ),
    ]
    PersonalVerification.objects.create(
        account=first,
        method="manual",
        academic_scope=AcademicScope.objects.create(
            institution=places[0], name="Ámbito", kind="institution"
        ),
        status="approved",
        decided_at=now,
        decided_by=accounts[1],
        evidence_reference="Medición sintética",
        decision_reason="Medición sintética",
    )
    profiles = Profile.objects.bulk_create(
        [
            Profile(
                account=account,
                full_name=f"Persona {i} {WORDS[i % 8].title()}",
                bio=f"Trabajo con {WORDS[i % 8]} y {WORDS[i // 8 % 8]}. " * 4,
                interests=f"{WORDS[i // 3 % 8]}, {WORDS[i // 5 % 8]}",
            )
            for i, account in enumerate(accounts)
        ],
        2000,
    )
    Education.objects.bulk_create(
        [
            Education(
                profile=profile,
                discipline=careers[i % 80],
                institution=places[i % 30],
                condition="student" if i % 3 else "graduate",
            )
            for i, profile in enumerate(profiles)
        ],
        2000,
    )
    Contact.objects.bulk_create(
        [
            Contact(profile=profile, kind="email", value=f"p{i}@example.org", is_visible=True)
            for i, profile in enumerate(profiles)
        ],
        2000,
    )
    rows = Opportunity.objects.bulk_create(
        [
            Opportunity(
                owner_account=accounts[i % len(accounts)],
                author=accounts[i % len(accounts)],
                title=f"Proyecto {i} de {WORDS[i % 8]}",
                description=f"Sobre {WORDS[i // 8 % 8]}. " * 20,
                area=WORDS[i % 8],
                responsible_label="Persona",
                lifecycle="active",
                published_at=now - timedelta(minutes=i),
                expires_at=now + timedelta(days=20),
                validity_revision=1,
            )
            for i in range(opportunities)
        ],
        2000,
    )
    Need.objects.bulk_create(
        [Need(opportunity=row, description="Apoyo", sort_order=0) for row in rows], 2000
    )
    OpportunityContact.objects.bulk_create(
        [OpportunityContact(opportunity=row, kind="email", value="x@example.org") for row in rows],
        2000,
    )
    Publication.objects.bulk_create(
        [
            Publication(
                owner_account=accounts[i % len(accounts)],
                author=accounts[i % len(accounts)],
                kind="news",
                status="published",
                title=f"Novedad {i} de {WORDS[i % 8]}",
                body="Texto sintético. " * 40,
                published_at=now - timedelta(minutes=i),
            )
            for i in range(publications)
        ],
        2000,
    )
    with connection.cursor() as cursor:
        cursor.execute("ANALYZE")
    return str(rows[0].pk), str(profiles[5].pk)


def client(password):
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    token = json.load(opener.open(BASE + "auth/csrf/"))["csrf_token"]
    request = urllib.request.Request(
        BASE + "auth/login/",
        json.dumps({"email": "medicion@example.invalid", "password": password}).encode(),
        {"Content-Type": "application/json", "X-CSRFToken": token, "Origin": BASE.split("/api")[0]},
    )
    opener.open(request).read()
    return "; ".join(f"{cookie.name}={cookie.value}" for cookie in jar)


def fetch(path, cookie):
    request = urllib.request.Request(BASE + path, headers={"Cookie": cookie} if cookie else {})
    started = time.perf_counter()
    with urllib.request.urlopen(request) as response:
        size = len(response.read())
    return (time.perf_counter() - started) * 1000, size


def measure(path, cookie, requests, workers):
    started = time.perf_counter()
    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(lambda _: fetch(path, cookie), range(requests)))
    elapsed = time.perf_counter() - started
    times = sorted(item[0] for item in results)
    return {
        "median_ms": round(statistics.median(times), 1),
        "p95_ms": round(times[int(len(times) * 0.95) - 1], 1),
        "max_ms": round(times[-1], 1),
        "per_second": round(requests / elapsed, 1),
        "bytes": results[0][1],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--perfiles", type=int, default=5000)
    parser.add_argument("--oportunidades", type=int, default=3000)
    parser.add_argument("--novedades", type=int, default=2000)
    parser.add_argument("--solicitudes", type=int, default=100)
    parser.add_argument("--concurrencia", type=int, default=10)
    parser.add_argument("--procesos", type=int, default=3)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    env = os.environ
    target = {
        "host": env.get("POSTGRES_HOST", "127.0.0.1"),
        "port": env.get("POSTGRES_PORT", "55432"),
        "user": env["POSTGRES_TEST_USER"],
        "password": env["POSTGRES_TEST_PASSWORD"],
    }
    database, password = f"entrepares_medicion_{uuid4().hex[:12]}", f"Medir#{uuid4().hex}"
    env.update(
        DJANGO_SETTINGS_MODULE="config.settings.development",
        DJANGO_DEBUG="false",
        DJANGO_ALLOWED_HOSTS="127.0.0.1",
        # El límite de lectura de contactos se ensaya aparte; aquí detendría la medición.
        IDENTITY_LIMITS_OVERRIDES='{"directory_detail": [1000000, 60, 1000000, 60]}',
        POSTGRES_DB=database,
        POSTGRES_USER=target["user"],
        POSTGRES_PASSWORD=target["password"],
    )
    with psycopg.connect(**target, dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        web = None
        try:
            import django

            django.setup()
            from django.core.management import call_command
            from django.db import connections

            call_command("migrate", interactive=False, verbosity=0)
            opportunity, profile = fill(args.perfiles, args.oportunidades, args.novedades, password)
            connections.close_all()
            web = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "gunicorn",
                    "config.wsgi",
                    "--chdir",
                    str(ROOT / "backend"),
                    "--bind",
                    f"127.0.0.1:{PORT}",
                    "--workers",
                    str(args.procesos),
                    "--log-level",
                    "warning",
                ]
            )
            for _ in range(60):
                try:
                    urllib.request.urlopen(BASE + "opportunities/?page_size=1").read()
                    break
                except (urllib.error.URLError, ConnectionError):
                    time.sleep(0.5)
            cookie = client(password)
            cases = {
                "oportunidades, primera página": ("opportunities/", ""),
                "oportunidades, búsqueda": ("opportunities/?q=salud", ""),
                "oportunidades, última página": (
                    f"opportunities/?page={max(1, args.oportunidades // 20)}",
                    "",
                ),
                "oportunidad, detalle": (f"opportunities/{opportunity}/", ""),
                "novedades, primera página": ("publications/", ""),
                "novedades, búsqueda": ("publications/?q=agua", ""),
                "bolsa, primera página": ("directory/profiles/", cookie),
                "bolsa, búsqueda": ("directory/profiles/?q=dise%C3%B1o", cookie),
                "bolsa, perfil": (f"directory/profiles/{profile}/", cookie),
                "cuenta propia": ("me/access/", cookie),
            }
            report = {
                "volume": {
                    "profiles": args.perfiles,
                    "opportunities": args.oportunidades,
                    "publications": args.novedades,
                },
                "environment": {
                    "python": platform.python_version(),
                    "cpu": os.cpu_count(),
                    "gunicorn_workers": args.procesos,
                    "network": "local, sin latencia",
                    "postgresql": admin.info.server_version,
                },
                "requests_per_case": args.solicitudes,
                "concurrency": {},
            }
            for workers in (1, args.concurrencia):
                report["concurrency"][str(workers)] = {
                    name: measure(path, who, args.solicitudes, workers)
                    for name, (path, who) in cases.items()
                }
        finally:
            if web:
                web.terminate()
                web.wait(15)
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(database))
            )
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
