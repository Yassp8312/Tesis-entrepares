"""Proyección pura API011; solo hechos tipados actuales, sin HTTP, ORM o entorno."""

from modules.access.contracts import Action as A
from modules.access.contracts import (
    ContextFacts,
    ContextKind,
    ResourceFacts,
    ResourceKind,
)
from modules.access.contracts.projection import (
    AccessStateUnavailable,
    OrganizationAccess,
    OwnAccessState,
)
from modules.access.policies import authorize, summarize_government_capabilities

CONTENT = (
    (
        ResourceKind.OPPORTUNITY,
        (
            A.OPPORTUNITY_PUBLISH,
            A.OPPORTUNITY_MANAGE_READ,
            A.OPPORTUNITY_UPDATE,
            A.OPPORTUNITY_CLOSE,
            A.OPPORTUNITY_EXTEND,
            A.OPPORTUNITY_REACTIVATE,
        ),
    ),
    (ResourceKind.PUBLICATION, (A.PUBLICATION_PUBLISH, A.PUBLICATION_MUTATE)),
)


def project_access_state(*, actor, facts, representations, now):
    from core.clock import as_utc

    now = as_utc(now)
    personal = ContextFacts(ContextKind.PERSONAL)

    def eligible(action, context, resource):
        return bool(
            authorize(
                action=action, actor=actor, context=context, resource=resource, facts=facts, now=now
            )
        )

    def intrinsic(context):
        result = set()
        for action in (A.DIRECTORY_READ, A.DIRECTORY_RESEARCHER_FILTER):
            if eligible(action, context, ResourceFacts(ResourceKind.DIRECTORY)):
                result.add(action.value)
        for kind, actions in CONTENT:
            resource = ResourceFacts(
                kind,
                owner_account_id=actor.account_id if context.kind is ContextKind.PERSONAL else None,
                owner_organization_id=context.organization_id,
            )
            result.update(action.value for action in actions if eligible(action, context, resource))
        return result

    capabilities = intrinsic(personal)
    for action, resource in (
        (
            A.PROFILE_SELF_MANAGE,
            ResourceFacts(ResourceKind.PROFILE, owner_account_id=actor.account_id),
        ),
        (A.REPORT_CREATE, ResourceFacts(ResourceKind.PROFILE)),
        (
            A.MEASURE_SELF_READ,
            ResourceFacts(ResourceKind.MEASURE, affected_account_id=actor.account_id),
        ),
        (
            A.MEASURE_REVIEW_REQUEST,
            ResourceFacts(ResourceKind.MEASURE, affected_account_id=actor.account_id),
        ),
    ):
        if eligible(action, personal, resource):
            capabilities.add(action.value)
    capabilities.update(summarize_government_capabilities(actor=actor, facts=facts, now=now))
    contexts = []
    for row in representations:
        if row.created_at > now:
            continue
        context = ContextFacts(ContextKind.ORGANIZATION, row.organization_id)
        codes = intrinsic(context)
        if eligible(
            A.ORGANIZATION_MANAGE,
            context,
            ResourceFacts(ResourceKind.ORGANIZATION, id=row.organization_id),
        ):
            codes.add(A.ORGANIZATION_MANAGE.value)
        contexts.append(
            OrganizationAccess(row.organization_id, row.name, row.id, tuple(sorted(codes)))
        )
    summary = set()
    for restriction in facts.restrictions:
        if (
            not restriction.is_ban
            or restriction.revoked_at is not None
            or now < restriction.starts_at
            or (restriction.ends_at is not None and now >= restriction.ends_at)
        ):
            continue
        if restriction.account_id == actor.account_id:
            summary.add(
                {
                    "personal": "Tienes restricciones activas sobre algunas acciones de tu contexto personal.",
                    "organization": "Tienes restricciones activas sobre algunas acciones al representar organizaciones.",
                    "both": "Tienes restricciones activas sobre algunas acciones en ambos contextos.",
                }[restriction.context.value]
            )
    if (
        len(contexts) > 100
        or len(capabilities) > 100
        or any(len(row.capabilities) > 100 for row in contexts)
    ):
        raise AccessStateUnavailable("SERVICE_UNAVAILABLE")
    return OwnAccessState(
        actor.personal_verified,
        tuple(sorted(capabilities)),
        tuple(contexts),
        tuple(sorted(summary)),
    )
