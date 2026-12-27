"""M07: reporte, decisión única, medidas y revisión, sin sanción automática."""

from django.db import IntegrityError, connection, transaction

from core.problems import Problem, invalid
from modules.moderation.models import (
    Decision,
    Measure,
    Report,
    Restriction,
    ReviewDecision,
    ReviewRequest,
)
from modules.moderation.selectors.records import (
    decision_projection,
    get_review,
    measure_projection,
    receipt_projection,
)


def _atomic():
    if not connection.in_atomic_block:
        raise RuntimeError("La moderación requiere la transacción del coordinador.")


def create_report(*, kind, target_id, reported_by, reason):
    """La cuenta bloqueada evita reportes abiertos repetidos de la misma persona."""
    _atomic()
    target = {f"{kind}_id": target_id}
    if Report.objects.filter(**target, reported_by_id=reported_by, decisions__isnull=True).exists():
        raise Problem("STATE_CONFLICT")
    return receipt_projection(
        Report.objects.create(**target, reported_by_id=reported_by, reason=reason)
    )


def _once(model, constraint, **values):
    try:
        with transaction.atomic():
            return model.objects.create(**values)
    except IntegrityError as error:
        diagnostic = getattr(error.__cause__, "diag", None)
        if getattr(diagnostic, "constraint_name", None) == constraint:
            raise Problem("STATE_CONFLICT") from None
        raise


def decide_report(*, report_id, decided_by, outcome, reason, content_action):
    _atomic()
    Report.objects.select_for_update().get(pk=report_id)
    row = _once(
        Decision,
        "uq_t27_key01",
        report_id=report_id,
        decided_by_id=decided_by,
        outcome=outcome,
        reason=reason,
        content_action=content_action,
    )
    return decision_projection(row)


def note_restoration(*, decision_id, reason):
    """El motivo queda junto a la decisión que ocultó; su resultado y autor no cambian."""
    _atomic()
    row = Decision.objects.select_for_update().get(pk=decision_id)
    row.reason = f"{row.reason}\n\n[Restaurado] {reason}"
    row.save(update_fields=("reason",))


def create_measure(*, decision_id, data, now, path="measures"):
    """Las capacidades ya existen en M08; la vía de revisión nunca es restringible."""
    _atomic()
    ban = data["kind"] == "ban"
    ends_at = data["ends_at"] if ban else None
    if ends_at is not None and ends_at <= now:
        raise invalid(f"{path}.ends_at", "past", "La fecha debe ser posterior a este momento.")
    row = Measure.objects.create(
        account_id=data["account_id"],
        source_decision_id=decision_id,
        kind=data["kind"],
        starts_at=now,
        ends_at=ends_at,
        note=data["note"],
    )
    pairs = {
        (item["capability_code"], item["context_kind"])
        for item in (data["restrictions"] if ban else ())
    }
    for code, context in sorted(pairs):
        Restriction.objects.create(measure=row, capability_id=code, context_kind=context)
    return measure_projection(row)


def revoke_measure(*, measure_id, revoked_by, now):
    _atomic()
    row = Measure.objects.select_for_update().get(pk=measure_id)
    if row.revoked_at is not None:
        raise Problem("STATE_CONFLICT")
    row.revoked_at, row.revoked_by_id = now, revoked_by
    row.save(update_fields=("revoked_at", "revoked_by"))


def request_review(*, measure_id, account_id, reason, now):
    _atomic()
    measure = Measure.objects.select_for_update().get(pk=measure_id)
    if measure.revoked_at is not None or (measure.ends_at is not None and measure.ends_at <= now):
        raise Problem("STATE_CONFLICT")
    if ReviewRequest.objects.filter(measure=measure, decisions__isnull=True).exists():
        raise Problem("STATE_CONFLICT")
    row = ReviewRequest.objects.create(measure=measure, requested_by_id=account_id, reason=reason)
    return get_review(row.pk)


def decide_review(*, request_id, decided_by, outcome, reason, replacement_measure_id):
    _atomic()
    row = _once(
        ReviewDecision,
        "uq_t31_key01",
        request_id=request_id,
        decided_by_id=decided_by,
        outcome=outcome,
        reason=reason,
        replacement_measure_id=replacement_measure_id,
    )
    return {
        "id": row.pk,
        "request_id": row.request_id,
        "decided_by": row.decided_by_id,
        "outcome": row.outcome,
        "reason": row.reason,
        "replacement_measure_id": row.replacement_measure_id,
        "created_at": row.created_at,
    }
