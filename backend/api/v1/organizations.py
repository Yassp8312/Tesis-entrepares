"""API031–042: solicitudes, revisión, perfil y representantes de entidades."""

from rest_framework import serializers

from api.cases import CaseView, ListCreateView, PageView, PublicCaseView
from api.fields import ReasonInput, ReviewDecisionInput, TextField
from api.serializers import JSONSerializer
from application import organizations

KINDS = ("university", "private", "state_other", "other")


class OrganizationRequestInput(JSONSerializer):
    name = TextField(max_length=200)
    kind = serializers.ChoiceField(choices=KINDS)
    institution_id = serializers.UUIDField(allow_null=True)
    description = TextField(max_length=5000, allow_null=True)
    evidence_reference = TextField(max_length=5000, allow_null=True, required=False, default=None)


class OwnRequestsView(ListCreateView):
    input_serializer_class = OrganizationRequestInput

    def get(self, request):
        return self.run(organizations.own_requests, **self.validated_query)

    def post(self, request):
        return self.run(organizations.request_organization, **self.validated_input)


class OwnRequestView(CaseView):
    def get(self, request, verification_id):
        return self.run(organizations.own_request, verification_id=verification_id)


class ReviewQueueView(PageView):
    def get(self, request):
        return self.run(organizations.review_queue, **self.validated_query)


class ReviewDetailView(CaseView):
    def get(self, request, verification_id):
        return self.run(organizations.review_detail, verification_id=verification_id)


class ReviewDecisionView(CaseView):
    input_serializer_class = ReviewDecisionInput

    def post(self, request, verification_id):
        return self.run(
            organizations.decide, verification_id=verification_id, **self.validated_input
        )


class PublicOrganizationView(PublicCaseView):
    def get(self, request, organization_id):
        return self.run(organizations.public_organization, organization_id=organization_id)


class OrganizationPatchInput(JSONSerializer):
    name = TextField(max_length=200, required=False)
    description = TextField(max_length=5000, allow_null=True, required=False)
    expected_updated_at = serializers.DateTimeField()


class ManagedOrganizationView(CaseView):
    input_serializer_class = OrganizationPatchInput

    def get(self, request, organization_id):
        return self.run(organizations.managed, organization_id=organization_id)

    def patch(self, request, organization_id):
        return self.run(
            organizations.update, organization_id=organization_id, **self.validated_input
        )


class RepresentationInput(JSONSerializer):
    account_id = serializers.UUIDField()


class RepresentativesView(ListCreateView):
    input_serializer_class = RepresentationInput

    def get(self, request, organization_id):
        return self.run(
            organizations.representatives, organization_id=organization_id, **self.validated_query
        )

    def post(self, request, organization_id):
        return self.run(
            organizations.designate, organization_id=organization_id, **self.validated_input
        )


class RepresentationRevokeView(CaseView):
    input_serializer_class = ReasonInput

    def post(self, request, organization_id, representation_id):
        return self.run(
            organizations.revoke,
            organization_id=organization_id,
            representation_id=representation_id,
            **self.validated_input,
        )
