"""Rutas de negocio API012–094 y API098–103; identidad conserva las suyas en `urls`."""

from django.urls import path

from api.v1 import academics, content, moderation, organizations, profiles

ORGANIZATION = "organizations/<uuid:organization_id>/"


def _managed(prefix, name):
    """Las rutas personales y de entidad comparten vista y difieren solo en el contexto."""
    opportunity = prefix + "opportunities/<uuid:opportunity_id>/"
    publication = prefix + "publications/<uuid:publication_id>/"
    transition = content.OpportunityTransitionView
    return [
        path(
            prefix + "opportunities/",
            content.ManagedOpportunitiesView.as_view(),
            name=name + "_opportunities",
        ),
        path(opportunity, content.ManagedOpportunityView.as_view(), name=name + "_opportunity"),
        *(
            path(
                f"{opportunity}{action}/",
                transition.as_view(transition=action),
                name=f"{name}_opportunity_{action}",
            )
            for action in ("close", "extend", "reactivate")
        ),
        path(
            opportunity + "history/",
            content.OpportunityHistoryView.as_view(),
            name=name + "_opportunity_history",
        ),
        path(
            prefix + "publications/",
            content.ManagedPublicationsView.as_view(),
            name=name + "_publications",
        ),
        path(publication, content.ManagedPublicationView.as_view(), name=name + "_publication"),
        path(
            publication + "withdraw/",
            content.PublicationWithdrawView.as_view(),
            name=name + "_publication_withdraw",
        ),
    ]


urlpatterns = [
    path("me/profile/", profiles.OwnProfileView.as_view(), name="own_profile"),
    path("directory/profiles/", profiles.DirectoryView.as_view(), name="directory_list"),
    path(
        "directory/profiles/<uuid:profile_id>/",
        profiles.DirectoryProfileView.as_view(),
        name="directory_profile",
    ),
    path("catalog/institutions/", profiles.InstitutionsView.as_view(), name="institutions"),
    path("catalog/disciplines/", profiles.DisciplinesView.as_view(), name="disciplines"),
    path("catalog/academic-scopes/", academics.ScopesView.as_view(), name="academic_scopes"),
    path(
        "governance/academic-scopes/",
        academics.ScopeCreateView.as_view(),
        name="academic_scope_create",
    ),
    path("me/verifications/", academics.OwnVerificationsView.as_view(), name="own_verifications"),
    path(
        "academic/verifications/",
        academics.VerificationQueueView.as_view(),
        name="verification_queue",
    ),
    path(
        "academic/verifications/<uuid:verification_id>/",
        academics.VerificationDetailView.as_view(),
        name="verification_detail",
    ),
    path(
        "academic/verifications/<uuid:verification_id>/decision/",
        academics.VerificationDecisionView.as_view(),
        name="verification_decide",
    ),
    path(
        "academic/researcher-requests/",
        academics.ResearcherRequestsView.as_view(),
        name="researcher_requests",
    ),
    path(
        "academic/researcher-requests/<uuid:request_id>/decision/",
        academics.ResearcherDecisionView.as_view(),
        name="researcher_decide",
    ),
    path(
        "academic/researcher-awards/",
        academics.ResearcherAwardsView.as_view(),
        name="researcher_awards",
    ),
    path(
        "academic/researcher-awards/<uuid:award_id>/end/",
        academics.ResearcherAwardEndView.as_view(),
        name="researcher_award_end",
    ),
    path(
        "me/organization-requests/",
        organizations.OwnRequestsView.as_view(),
        name="own_organization_requests",
    ),
    path(
        "me/organization-requests/<uuid:verification_id>/",
        organizations.OwnRequestView.as_view(),
        name="own_organization_request",
    ),
    path(
        "administration/organization-verifications/",
        organizations.ReviewQueueView.as_view(),
        name="organization_queue",
    ),
    path(
        "administration/organization-verifications/<uuid:verification_id>/",
        organizations.ReviewDetailView.as_view(),
        name="organization_review",
    ),
    path(
        "administration/organization-verifications/<uuid:verification_id>/decision/",
        organizations.ReviewDecisionView.as_view(),
        name="organization_decide",
    ),
    path(ORGANIZATION, organizations.PublicOrganizationView.as_view(), name="organization_public"),
    path(
        ORGANIZATION + "manage/",
        organizations.ManagedOrganizationView.as_view(),
        name="organization_manage",
    ),
    path(
        ORGANIZATION + "representatives/",
        organizations.RepresentativesView.as_view(),
        name="representatives",
    ),
    path(
        ORGANIZATION + "representatives/<uuid:representation_id>/revoke/",
        organizations.RepresentationRevokeView.as_view(),
        name="representation_revoke",
    ),
    path("opportunities/", content.PublicOpportunitiesView.as_view(), name="opportunities"),
    path(
        "opportunities/<uuid:opportunity_id>/",
        content.PublicOpportunityView.as_view(),
        name="opportunity",
    ),
    path("publications/", content.PublicPublicationsView.as_view(), name="publications"),
    path(
        "publications/<uuid:publication_id>/",
        content.PublicPublicationView.as_view(),
        name="publication",
    ),
    *_managed("me/", "own"),
    *_managed(ORGANIZATION, "organization"),
    path("governance/highlights/", content.HighlightsView.as_view(), name="highlights"),
    path(
        "governance/highlights/<uuid:highlight_id>/revoke/",
        content.HighlightRevokeView.as_view(),
        name="highlight_revoke",
    ),
    path("reports/", moderation.ReportCreateView.as_view(), name="report_create"),
    path("me/reports/", moderation.OwnReportsView.as_view(), name="own_reports"),
    path("administration/reports/", moderation.ReportQueueView.as_view(), name="report_queue"),
    path(
        "administration/reports/<uuid:report_id>/",
        moderation.ReportDetailView.as_view(),
        name="report_detail",
    ),
    path(
        "administration/reports/<uuid:report_id>/decision/",
        moderation.ReportDecisionView.as_view(),
        name="report_decide",
    ),
    path(
        "administration/hidden-content/",
        moderation.HiddenContentView.as_view(),
        name="hidden_content",
    ),
    path(
        "administration/hidden-content/restore/",
        moderation.HiddenContentRestoreView.as_view(),
        name="hidden_content_restore",
    ),
    path("me/measures/", moderation.OwnMeasuresView.as_view(), name="own_measures"),
    path("me/measures/<uuid:measure_id>/", moderation.OwnMeasureView.as_view(), name="own_measure"),
    path(
        "me/measures/<uuid:measure_id>/review-requests/",
        moderation.ReviewRequestView.as_view(),
        name="measure_review_request",
    ),
    path("me/measure-review-requests/", moderation.OwnReviewsView.as_view(), name="own_reviews"),
    path(
        "administration/measure-review-requests/",
        moderation.ReviewQueueView.as_view(),
        name="review_queue",
    ),
    path(
        "administration/measure-review-requests/<uuid:request_id>/",
        moderation.ReviewDetailView.as_view(),
        name="review_detail",
    ),
    path(
        "administration/measure-review-requests/<uuid:request_id>/decision/",
        moderation.ReviewDecisionView.as_view(),
        name="review_decide",
    ),
    path(
        "governance/delegable-capabilities/",
        academics.DelegableCapabilitiesView.as_view(),
        name="delegable_capabilities",
    ),
    path("governance/grants/", academics.GrantsView.as_view(), name="grants"),
    path(
        "governance/grants/<uuid:grant_id>/end/", academics.GrantEndView.as_view(), name="grant_end"
    ),
    path("governance/institutional-domains/", academics.DomainsView.as_view(), name="domains"),
    path(
        "governance/institutional-domains/<uuid:domain_id>/decision/",
        academics.DomainDecisionView.as_view(),
        name="domain_decide",
    ),
    path("administration/audit-events/", moderation.AuditEventsView.as_view(), name="audit_events"),
    path(
        "administration/audit-events/<uuid:audit_event_id>/",
        moderation.AuditEventView.as_view(),
        name="audit_event",
    ),
]
