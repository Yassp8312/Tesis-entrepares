"""M03 aplica un respaldo automático solo tras evidencia de control y PB03 configurado."""

from django.db import connection

from modules.academics.contracts.confirmation import AutomaticBackingEvidence
from modules.academics.models import InstitutionalDomain, PersonalVerification


def apply_automatic_backing(*, evidence: AutomaticBackingEvidence):
    if not connection.in_atomic_block:
        raise RuntimeError("El respaldo requiere transacción del coordinador.")
    if (
        type(evidence) is not AutomaticBackingEvidence
        or type(evidence.procedure_reference) is not str
        or not evidence.procedure_reference.strip()
        or len(evidence.procedure_reference) > 1000
    ):
        raise ValueError("El respaldo requiere evidencia interna y procedimiento acreditado.")
    domain = InstitutionalDomain.objects.select_for_update().filter(pk=evidence.domain_id).first()
    if (
        domain is None
        or domain.status != "recognized"
        or domain.decided_by_id is None
        or domain.decided_at is None
        or domain.decided_at > evidence.confirmed_at
        or not domain.evidence_reference
        or not domain.evidence_reference.strip()
    ):
        return None
    record = PersonalVerification.objects.create(
        account_id=evidence.account_id,
        challenge_id=evidence.challenge_id,
        domain_id=domain.pk,
        method="institutional_email",
        status="approved",
        decided_at=evidence.confirmed_at,
        decided_by=None,
        evidence_reference=evidence.procedure_reference,
        decision_reason="automatic_email_confirmation",
        created_at=evidence.confirmed_at,
    )
    return record.pk
