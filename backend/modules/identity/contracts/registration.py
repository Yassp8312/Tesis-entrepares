"""Contratos de alta ordinaria; sin credenciales en recibos o representaciones."""

import re
from dataclasses import dataclass, field
from uuid import UUID


@dataclass(frozen=True, slots=True)
class EmailConfirmationPolicy:
    # Concreción técnica inicial, sustituible por configuración del servidor.
    # key_version identifica metadatos: no es una clave ni una firma utilizable.
    ttl_seconds: int = 86400
    key_version: str = "v1"

    def __post_init__(self):
        if type(self.ttl_seconds) is not int or not 60 <= self.ttl_seconds <= 604800:
            raise ValueError("La vigencia técnica de confirmación no es válida.")
        if (
            type(self.key_version) is not str
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,31}", self.key_version) is None
            or self.key_version == "sample-only"
        ):
            raise ValueError("La versión de confirmación debe ser una configuración funcional.")


@dataclass(frozen=True, slots=True)
class RegistrationIssue:
    field: str
    code: str


class RegistrationInputError(Exception):
    def __init__(self, issues: tuple[RegistrationIssue, ...]):
        self.issues = issues
        super().__init__("Los datos de registro no cumplen el contrato.")


@dataclass(frozen=True, slots=True)
class NewRegistrationAccount:
    account_id: UUID
    email: str = field(repr=False)
