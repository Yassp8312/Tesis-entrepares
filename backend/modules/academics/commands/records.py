"""M03: transiciones de respaldo, distinción y dominio, con el expediente bloqueado."""

import re

from django.db import IntegrityError, transaction

from core.problems import Problem, invalid
from modules.academics.models import (
    Institution,
    InstitutionalDomain,
    PersonalVerification,
    ResearcherAward,
    ResearcherRequest,
)
from modules.academics.selectors.catalog import badge_projection
from modules.academics.selectors.records import (
    award_projection,
    domain_projection,
    has_award,
    own_verification_projection,
    request_projection,
    verification_projection,
)

LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
# Un proveedor general no acredita pertenencia a ninguna institución.
GENERAL_PROVIDERS = frozenset(
    "gmail.com googlemail.com outlook.com hotmail.com live.com yahoo.com yahoo.es icloud.com "
    "proton.me protonmail.com nauta.cu nauta.com.cu".split()
)


def _create(model, constraint, **values):
    try:
        with transaction.atomic():
            return model.objects.create(**values)
    except IntegrityError as error:
        diagnostic = getattr(error.__cause__, "diag", None)
        if getattr(diagnostic, "constraint_name", None) == constraint:
            raise Problem("STATE_CONFLICT") from None
        raise


def request_verification(*, account_id, academic_scope_id, evidence_reference):
    row = _create(
        PersonalVerification,
        "uq_t12_02",
        account_id=account_id,
        method="manual",
        academic_scope_id=academic_scope_id,
        evidence_reference=evidence_reference,
    )
    return own_verification_projection(row)


def merge_evidence(current, added):
    """La referencia aportada en la revisión no borra la que presentó la persona."""
    if not added:
        return current
    return (f"{current}\n\n[Revisión] {added}" if current else added)[:10000]


def decide_verification(*, verification_id, decision, reason, evidence_reference, reviewer_id, now):
    row = PersonalVerification.objects.select_for_update().get(pk=verification_id)
    if row.status != "pending" or row.method != "manual":
        raise Problem("STATE_CONFLICT")
    row.evidence_reference = merge_evidence(row.evidence_reference, evidence_reference)
    if decision == "approved" and not row.evidence_reference:
        raise invalid(
            "evidence_reference", "required", "Registra el respaldo revisado antes de aprobar."
        )
    row.status, row.decision_reason = decision, reason
    row.decided_by_id, row.decided_at = reviewer_id, now
    row.save()
    return verification_projection(row)


def normalize_domain(value):
    text = value.strip().rstrip(".").lower()
    try:
        text = text.encode("idna").decode("ascii")
    except UnicodeError:
        text = ""
    labels = text.split(".")
    if (
        len(text) > 253
        or len(labels) < 2
        or any(LABEL.fullmatch(label) is None for label in labels)
        or labels[-1].isdigit()
    ):
        raise invalid("domain_ascii", "invalid_domain", "Escribe un dominio válido, sin @.")
    if text in GENERAL_PROVIDERS:
        raise invalid(
            "domain_ascii", "general_provider", "Un correo general no identifica una institución."
        )
    return text


def propose_domain(*, domain_ascii, institution_id, evidence_reference):
    domain = normalize_domain(domain_ascii)
    if not Institution.objects.filter(pk=institution_id).exists():
        raise invalid("institution_id", "not_found", "La institución no existe.")
    return domain_projection(
        _create(
            InstitutionalDomain,
            "uq_t11_key01",
            domain_ascii=domain,
            institution_id=institution_id,
            evidence_reference=evidence_reference,
        )
    )


def decide_domain(*, domain_id, status, evidence_reference, reviewer_id, now):
    """Retirar un dominio impide respaldos nuevos; no revoca los ya concedidos."""
    row = InstitutionalDomain.objects.select_for_update().filter(pk=domain_id).first()
    if row is None:
        raise Problem("NOT_FOUND")
    if row.status == status:
        raise Problem("STATE_CONFLICT")
    before = row.status
    row.status = status
    row.evidence_reference = merge_evidence(row.evidence_reference, evidence_reference)
    row.decided_by_id, row.decided_at = reviewer_id, now
    row.save()
    return before, domain_projection(row)


def request_researcher(*, account_id, academic_scope_id, justification, requested_by):
    # La cuenta destinataria está bloqueada por el coordinador y serializa este control.
    if (
        has_award(account_id=account_id, academic_scope_id=academic_scope_id)
        or ResearcherRequest.objects.filter(
            account_id=account_id, academic_scope_id=academic_scope_id, decision="pending"
        ).exists()
    ):
        raise Problem("STATE_CONFLICT")
    return request_projection(
        ResearcherRequest.objects.create(
            account_id=account_id,
            academic_scope_id=academic_scope_id,
            justification=justification,
            requested_by_id=requested_by,
        )
    )


def decide_researcher(*, request_id, decision, reason, reviewer_id, now):
    row = ResearcherRequest.objects.select_for_update().get(pk=request_id)
    if row.decision != "pending":
        raise Problem("STATE_CONFLICT")
    row.decision, row.decision_reason = decision, reason
    row.decided_by_id, row.decided_at = reviewer_id, now
    row.save()
    award = None
    if decision == "approved":
        award = _award(row.account_id, row.academic_scope_id, row.pk, reason, reviewer_id)
    return request_projection(row), award


def _award(account_id, academic_scope_id, source_request_id, justification, awarded_by):
    if has_award(account_id=account_id, academic_scope_id=academic_scope_id):
        raise Problem("STATE_CONFLICT")
    row = ResearcherAward.objects.create(
        account_id=account_id,
        academic_scope_id=academic_scope_id,
        source_request_id=source_request_id,
        justification=justification,
        awarded_by_id=awarded_by,
    )
    return badge_projection(row)


def award_researcher(
    *, account_id, academic_scope_id, source_request_id, justification, awarded_by
):
    if source_request_id:
        source = ResearcherRequest.objects.select_for_update().filter(pk=source_request_id).first()
        if (
            source is None
            or source.account_id != account_id
            or source.academic_scope_id != academic_scope_id
        ):
            raise invalid(
                "source_request_id",
                "mismatch",
                "La solicitud no corresponde a la persona y ámbito.",
            )
        if (
            source.decision != "approved"
            or ResearcherAward.objects.filter(source_request=source).exists()
        ):
            raise Problem("STATE_CONFLICT")
    return _award(account_id, academic_scope_id, source_request_id, justification, awarded_by)


def end_award(*, award_id, reason, ended_by, now):
    """Termina la distinción sin borrar su concesión; el motivo queda en el mismo expediente."""
    row = ResearcherAward.objects.select_for_update().get(pk=award_id)
    if row.ended_at is not None:
        raise Problem("STATE_CONFLICT")
    row.justification = f"{row.justification}\n\n[Retirada] {reason}"
    row.ended_at, row.ended_by_id = now, ended_by
    row.save()
    return award_projection(row)
