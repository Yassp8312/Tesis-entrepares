"""API020–030 y API088–094: ámbitos, respaldo, distinción, dominios y delegaciones."""

from rest_framework import serializers

from api.cases import CaseView, ListCreateView, PageView
from api.fields import ReasonInput, ReviewDecisionInput, TextField
from api.serializers import JSONSerializer, PageQuerySerializer
from application import academics

STATUSES = ("pending", "approved", "rejected", "withdrawn")


class ScopesQuery(PageQuerySerializer):
    institution_id = serializers.UUIDField(required=False)


class ScopesView(PageView):
    query_serializer_class = ScopesQuery

    def get(self, request):
        return self.run(academics.scopes, **self.validated_query)


class ScopeInput(JSONSerializer):
    institution_id = serializers.UUIDField()
    parent_id = serializers.UUIDField(allow_null=True)
    name = TextField(max_length=200)
    kind = serializers.ChoiceField(choices=("institution", "faculty", "career", "other"))


class ScopeCreateView(CaseView):
    input_serializer_class = ScopeInput
    success_status = 201

    def post(self, request):
        return self.run(academics.create_scope, **self.validated_input)


class ManualVerificationInput(JSONSerializer):
    academic_scope_id = serializers.UUIDField()
    evidence_reference = TextField(max_length=5000, allow_null=True, required=False, default=None)


class OwnVerificationsView(ListCreateView):
    input_serializer_class = ManualVerificationInput

    def get(self, request):
        return self.run(academics.own_verifications, **self.validated_query)

    def post(self, request):
        return self.run(academics.request_verification, **self.validated_input)


class ReviewQuery(PageQuerySerializer):
    academic_scope_id = serializers.UUIDField(required=False)
    status = serializers.ChoiceField(choices=STATUSES, required=False)


class VerificationQueueView(PageView):
    query_serializer_class = ReviewQuery

    def get(self, request):
        return self.run(academics.review_queue, **self.validated_query)


class VerificationDetailView(CaseView):
    def get(self, request, verification_id):
        return self.run(academics.review_detail, verification_id=verification_id)


class VerificationDecisionView(CaseView):
    input_serializer_class = ReviewDecisionInput

    def post(self, request, verification_id):
        return self.run(
            academics.decide_verification,
            verification_id=verification_id,
            **self.validated_input,
        )


class ResearcherRequestInput(JSONSerializer):
    account_id = serializers.UUIDField()
    academic_scope_id = serializers.UUIDField()
    justification = TextField(max_length=5000)


class ResearcherRequestsView(ListCreateView):
    input_serializer_class = ResearcherRequestInput

    def get(self, request):
        return self.run(academics.researcher_requests, **self.validated_query)

    def post(self, request):
        return self.run(academics.request_researcher, **self.validated_input)


class ResearcherDecisionInput(ReasonInput):
    decision = serializers.ChoiceField(choices=("approved", "rejected"))


class ResearcherDecisionView(CaseView):
    input_serializer_class = ResearcherDecisionInput

    def post(self, request, request_id):
        return self.run(academics.decide_researcher, request_id=request_id, **self.validated_input)


class ResearcherAwardInput(ResearcherRequestInput):
    source_request_id = serializers.UUIDField(allow_null=True)


class AwardsQuery(PageQuerySerializer):
    academic_scope_id = serializers.UUIDField(required=False)


class ResearcherAwardsView(ListCreateView):
    query_serializer_class = AwardsQuery
    input_serializer_class = ResearcherAwardInput

    def get(self, request):
        return self.run(academics.researcher_awards, **self.validated_query)

    def post(self, request):
        return self.run(academics.award_researcher, **self.validated_input)


class ResearcherAwardEndView(CaseView):
    input_serializer_class = ReasonInput

    def post(self, request, award_id):
        return self.run(academics.end_researcher_award, award_id=award_id, **self.validated_input)


class DelegableCapabilitiesView(PageView):
    def get(self, request):
        return self.run(academics.delegable_capabilities, **self.validated_query)


class GrantsQuery(PageQuerySerializer):
    academic_scope_id = serializers.UUIDField(required=False)


class GrantInput(JSONSerializer):
    account_id = serializers.UUIDField()
    capability_code = TextField(max_length=80)
    scope_kind = serializers.ChoiceField(choices=("global", "academic", "organization"))
    academic_scope_id = serializers.UUIDField(allow_null=True)
    organization_id = serializers.UUIDField(allow_null=True)
    parent_grant_id = serializers.UUIDField(allow_null=True)
    valid_until = serializers.DateTimeField(allow_null=True)

    def validate(self, data):
        expected = {
            "academic_scope_id": data["scope_kind"] == "academic",
            "organization_id": data["scope_kind"] == "organization",
        }
        errors = {
            name: ["El ámbito indicado no corresponde a su clase."]
            for name, required in expected.items()
            if (data[name] is not None) is not required
        }
        if errors:
            raise serializers.ValidationError(errors)
        return data


class GrantsView(ListCreateView):
    query_serializer_class = GrantsQuery
    input_serializer_class = GrantInput

    def get(self, request):
        return self.run(academics.grants, **self.validated_query)

    def post(self, request):
        return self.run(academics.delegate, **self.validated_input)


class GrantEndView(CaseView):
    input_serializer_class = ReasonInput

    def post(self, request, grant_id):
        return self.run(academics.end_grant, grant_id=grant_id, **self.validated_input)


class DomainInput(JSONSerializer):
    domain_ascii = TextField(max_length=253)
    institution_id = serializers.UUIDField()
    evidence_reference = TextField(max_length=5000)


class DomainsView(ListCreateView):
    input_serializer_class = DomainInput

    def get(self, request):
        return self.run(academics.domains, **self.validated_query)

    def post(self, request):
        return self.run(academics.propose_domain, **self.validated_input)


class DomainDecisionInput(ReasonInput):
    status = serializers.ChoiceField(choices=("recognized", "withdrawn"))
    evidence_reference = TextField(max_length=5000)


class DomainDecisionView(CaseView):
    input_serializer_class = DomainDecisionInput

    def post(self, request, domain_id):
        return self.run(academics.decide_domain, domain_id=domain_id, **self.validated_input)
