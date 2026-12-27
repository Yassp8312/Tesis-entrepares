"""Vías externas admitidas: normaliza el valor y deriva un enlace de esquema cerrado."""

import re
from urllib.parse import quote

from core.problems import invalid

KINDS = ("email", "phone", "whatsapp", "telegram")
_EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_TELEGRAM = re.compile(r"[A-Za-z][A-Za-z0-9_]{4,31}")


def _phone(value, path):
    if re.fullmatch(r"\+?[0-9() .-]+", value) is None:
        raise invalid(path, "invalid_phone", "Escribe un número de teléfono válido.")
    digits = re.sub(r"[^0-9]", "", value)
    # Ocho dígitos sin prefijo corresponden a la numeración nacional de Cuba.
    if not value.startswith("+") and len(digits) == 8:
        digits = "53" + digits
    if not 8 <= len(digits) <= 15:
        raise invalid(path, "invalid_phone", "Escribe un número de teléfono válido.")
    return "+" + digits


def normalize_contact(*, kind, value, path="value"):
    value = value.strip()
    if kind == "email":
        if len(value) > 254 or _EMAIL.fullmatch(value) is None:
            raise invalid(path, "invalid_email", "Escribe un correo electrónico válido.")
        return value
    if kind in ("phone", "whatsapp"):
        return _phone(value, path)
    if kind == "telegram":
        name = re.sub(r"^(?:https?://)?(?:www\.)?t\.me/|^@", "", value).rstrip("/")
        if _TELEGRAM.fullmatch(name) is None:
            raise invalid(path, "invalid_telegram", "Escribe un usuario de Telegram válido.")
        return "@" + name
    raise invalid(path, "invalid_choice", "El medio de contacto no está admitido.")


def external_url(*, kind, value):
    if kind == "email":
        return "mailto:" + quote(value, safe="@.+-_")
    if kind == "phone":
        return "tel:" + value
    if kind == "whatsapp":
        return "https://wa.me/" + value.lstrip("+")
    if kind == "telegram":
        return "https://t.me/" + value.lstrip("@")
    raise ValueError("Medio de contacto no admitido.")


def normalize_contacts(contacts, *, path="contacts"):
    """Conserva el orden elegido y rechaza dos veces la misma vía."""
    result, seen = [], set()
    for index, item in enumerate(contacts):
        value = normalize_contact(
            kind=item["kind"], value=item["value"], path=f"{path}[{index}].value"
        )
        key = (item["kind"], value.casefold())
        if key in seen:
            raise invalid(f"{path}[{index}].value", "duplicate", "Este contacto está repetido.")
        seen.add(key)
        result.append({**item, "value": value})
    return result
