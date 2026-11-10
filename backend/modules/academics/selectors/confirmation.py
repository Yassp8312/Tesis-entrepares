"""Reconocimiento exacto: no infiere pertenencia por sufijo o institución declarada."""

from django.db import connection

from modules.academics.models import InstitutionalDomain


def lock_recognized_domain(*, email):
    if not connection.in_atomic_block:
        raise RuntimeError("El dominio requiere transacción del coordinador.")
    try:
        domain = email.rsplit("@", 1)[1].encode("idna").decode("ascii").lower()
    except (IndexError, UnicodeError):
        return None
    record = InstitutionalDomain.objects.filter(domain_ascii=domain).select_for_update().first()
    if record is None or record.status != "recognized":
        return None
    return record.pk
