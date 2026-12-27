"""Apoyo de los ensayos de negocio: mundo ficticio, sesiones reales y contrato OpenAPI."""

import json
from functools import cache
from pathlib import Path
from uuid import UUID

from django.test import Client
from jsonschema import Draft202012Validator, FormatChecker

from application.authority import Session
from config import demo
from config.policies import operational_policy
from core.clock import SystemClock
from core.correlation import OperationContext
from modules.identity.models import Account

PASSWORD = "Colaborar#Ensayo-2026"
BASE = "/api/v1/"
OPENAPI = Path(__file__).resolve().parents[3] / "docs/contratos/openapi.json"
EXERCISED = set()
# API012 describe «si todavía no existe devuelve 404» en su permiso, pero omite 404 en
# `responses`. Se aplica la regla escrita y la omisión queda registrada en DR-E01.
CONTRACT_OMISSIONS = {("API012", 404)}


@cache
def contract():
    document = json.loads(OPENAPI.read_text(encoding="utf-8"))
    operations = {}
    for path, methods in document["paths"].items():
        for method, operation in methods.items():
            if "operationId" in operation:
                operations[(method.upper(), tuple(path.strip("/").split("/")))] = operation
    return document, operations


def match(method, path):
    """Prefiere la ruta literal cuando también encaja una con parámetros."""
    parts = path.split("?")[0].removeprefix(BASE).strip("/").split("/")
    found = [
        (sum(item.startswith("{") for item in template), operation)
        for (verb, template), operation in contract()[1].items()
        if verb == method
        and len(template) == len(parts)
        and all(
            expected == actual or expected.startswith("{") and _is_uuid(actual)
            for expected, actual in zip(template, parts, strict=True)
        )
    ]
    assert found, f"Sin contrato: {method} {path}"
    return min(found, key=lambda item: item[0])[1]


def _is_uuid(value):
    try:
        return str(UUID(value)) == value
    except ValueError:
        return False


def _resolve(document, node):
    while "$ref" in node:
        target = document
        for part in node["$ref"].removeprefix("#/").split("/"):
            target = target[part]
        node = target
    return node


def check_contract(method, path, response):
    document, _ = contract()
    operation = match(method, path)
    declared = operation["responses"].get(str(response.status_code))
    if (operation["x-contract-id"], response.status_code) in CONTRACT_OMISSIONS:
        declared = {"$ref": f"#/components/responses/Error{response.status_code}"}
    assert declared, f"{method} {path}: {response.status_code} no está en el contrato"
    schema = _resolve(document, declared)["content"]["application/json"]["schema"]
    validator = Draft202012Validator(
        {**schema, "components": document["components"]}, format_checker=FormatChecker()
    )
    errors = [
        f"{'/'.join(map(str, e.path))}: {e.message}" for e in validator.iter_errors(response.json())
    ]
    assert not errors, f"{method} {path}: {errors[:5]}"
    assert response["Cache-Control"] == "no-store" and response["X-Request-ID"]
    EXERCISED.add(operation["x-contract-id"])


class Api:
    """Cliente con sesión y CSRF nativos; contrasta cada respuesta con el contrato."""

    def __init__(self, account=None, organization=None):
        self.client = Client(enforce_csrf_checks=True)
        self.organization = organization
        self.account_id = account.pk if account else None
        if account:
            self.client.force_login(account)

    def __call__(self, method, path, body=None, expect=200, problem=None, **query):
        headers = {}
        if self.organization:
            headers["X-Organization-ID"] = str(self.organization)
        if method != "GET":
            headers["X-CSRFToken"] = self.client.get(BASE + "auth/csrf/").json()["csrf_token"]
        response = self.client.generic(
            method,
            BASE + path,
            json.dumps(body) if body is not None else b"",
            content_type="application/json",
            query_params=query or None,
            headers=headers,
        )
        assert response.status_code == expect, (
            method,
            path,
            response.status_code,
            response.content,
        )
        if problem:
            assert response.json()["code"] == problem, response.content
        check_contract(method, BASE + path, response)
        return response.json()

    def get(self, path, expect=200, problem=None, **query):
        return self("GET", path, None, expect, problem, **query)

    def post(self, path, body=None, expect=201, problem=None):
        return self("POST", path, body if body is not None else {}, expect, problem)


def configure(settings):
    settings.ACCESS_TRUSTED_ROOT_IDS = list(demo.ROOT_IDS)
    settings.ACCESS_POLICY_REFERENCES = json.dumps(dict.fromkeys(demo.CONDITIONS, demo.REFERENCE))
    settings.ACCESS_ALLOWED_AUDIT_TYPES = list(demo.AUDIT_TYPES)
    settings.RECOVERY_PROCEDURE = demo.RECOVERY_PROCEDURE
    settings.RECOVERY_TRUSTED_ROOT_IDS = list(demo.RECOVERY_ROOT_IDS)
    settings.ORGANIZATION_ONBOARDING_KINDS = ["university", "private"]
    # Los contadores viven fuera de la transacción de prueba y se ensayan por separado.
    wide = [1_000_000, 60, 1_000_000, 60]
    settings.IDENTITY_LIMITS_OVERRIDES = json.dumps(
        {"global_ip": wide[:2], "business_write": wide, "directory_detail": wide}
    )
    settings.EMAIL_CONFIRMATION_PUBLIC_ORIGIN = "https://entrepares.example"


def session(account, clock=None):
    return Session(
        account.pk if account else None,
        operational_policy(),
        OperationContext.start(clock=clock or SystemClock()),
    )


def person(label):
    return Account.objects.get(email=f"{label}@demo.entrepares.test")
