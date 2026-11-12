"""Contadores técnicos: referencias HMAC, nunca identificadores o credenciales en claro."""

import re
from dataclasses import dataclass


class AttemptLimitsUnavailable(Exception):
    def __init__(self):
        super().__init__("La protección de intentos no está disponible.")


@dataclass(frozen=True, slots=True)
class BucketCharge:
    key: str
    maximum: int
    seconds: int

    def __post_init__(self):
        if type(self.key) is not str or re.fullmatch(r"[0-9a-f]{64}", self.key) is None:
            raise ValueError("Se requiere una referencia técnica HMAC válida.")
        if type(self.maximum) is not int or not 1 <= self.maximum <= 1000000:
            raise ValueError("El máximo de intentos no es válido.")
        if type(self.seconds) is not int or not 1 <= self.seconds <= 86400:
            raise ValueError("La ventana de intentos no es válida.")


@dataclass(frozen=True, slots=True)
class AttemptAdmission:
    allowed: bool
    retry_after: int = 0
