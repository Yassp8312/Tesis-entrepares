"""Referencias fijas de la demostración local; nunca se cargan en producción."""

from uuid import UUID, uuid5

NAMESPACE = UUID("5b0f5f0e-6c1c-4f5e-9d0a-8f3f1c0d2e10")
REFERENCE = "DR-E01 decisiones operativas provisionales, 27 de diciembre de 2026"
# La recuperación solo admite su procedimiento ya adoptado, no una referencia libre.
RECOVERY_PROCEDURE = "DR-SP03-T06-01"
CONDITIONS = (
    "Q03_Q08_opportunity_calendar",
    "RF45_publication_mutation",
    "RF59_researcher_filter",
    "PB03_academic_governance",
    "Q05_researcher_protocol",
    "PB03_domain_governance",
    "PB06_Q11_highlight_rules",
    "PB01_Q07_ban_scope",
    "PB01_Q07_ban_review_ready",
)
ADMIN_CAPABILITIES = (
    "academics.scope.manage",
    "academics.domain.manage",
    "organizations.verification.review",
    "publications.highlight",
    "moderation.review",
    "audit.read",
    "identity.recovery.review",
)
FACULTY_CAPABILITIES = (
    "academics.scope.manage",
    "academics.verification.review",
    "academics.researcher.request",
    "academics.researcher.award",
)
AUDIT_TYPES = (
    "academics",
    "access",
    "identity",
    "moderation",
    "opportunities",
    "organizations",
    "publications",
)


def demo_id(label):
    return uuid5(NAMESPACE, label)


def root_id(owner, capability):
    return demo_id(f"root:{owner}:{capability}")


ROOT_IDS = [
    str(root_id(owner, code))
    for owner, codes in (("admin", ADMIN_CAPABILITIES), ("facultad", FACULTY_CAPABILITIES))
    for code in codes
]
RECOVERY_ROOT_IDS = [str(root_id("admin", "identity.recovery.review"))]
