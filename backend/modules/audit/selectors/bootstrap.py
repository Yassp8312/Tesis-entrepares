"""M10 contrasta la procedencia inicial sin exponer el historial completo."""

from modules.audit.models import AuditEvent


def matches_bootstrap_evidence(*, grant_id, operator_id, evidence_id, digest):
    return AuditEvent.objects.filter(
        action_code="access.bootstrap.create",
        resource_kind="access.grant",
        resource_id=grant_id,
        actor_account_id=operator_id,
        after_state__authorization_id=str(evidence_id),
        after_state__authorization_sha256=digest,
    ).exists()
