"""API043–075: oportunidades, novedades, eventos y destacados.

Las rutas personales y de entidad comparten vista; `organization_id` procede de la URL.
"""

from zoneinfo import available_timezones

from rest_framework import serializers

from api.cases import CaseView, ListCreateView, PageView, PublicCaseView
from api.fields import ContactInput, ReasonInput, TextField, VersionField, VersionInput
from api.serializers import JSONSerializer, PageQuerySerializer, QueryBooleanField
from application import opportunities, publications


class NeedInput(JSONSerializer):
    description = TextField(max_length=5000)
    discipline_id = serializers.UUIDField(allow_null=True)


class FundingInput(JSONSerializer):
    estimated_amount = serializers.RegexField(r"^(0|[1-9][0-9]{0,15})\.[0-9]{2}$", max_length=19)
    currency_code = serializers.RegexField(r"^[A-Z]{3}$", max_length=3)
    coverage = serializers.ChoiceField(choices=("project", "collaboration"))
    payment_kind = serializers.ChoiceField(choices=("one_off", "monthly", "other"))
    payment_detail = TextField(max_length=5000, allow_null=True)

    def validate(self, data):
        if data["payment_kind"] == "other" and not data["payment_detail"]:
            raise serializers.ValidationError(
                {"payment_detail": ["Explica la modalidad o el período de pago."]}
            )
        return data


class OpportunityInput(JSONSerializer):
    title = TextField(max_length=200)
    description = TextField(max_length=10000)
    area = TextField(max_length=150)
    responsible_label = TextField(max_length=200)
    needs = NeedInput(many=True, min_length=1, max_length=100)
    funding = FundingInput(allow_null=True)
    public_contacts = ContactInput(many=True, min_length=1, max_length=50)


class OpportunityPatchInput(JSONSerializer):
    title = TextField(max_length=200, required=False)
    description = TextField(max_length=10000, required=False)
    area = TextField(max_length=150, required=False)
    responsible_label = TextField(max_length=200, required=False)
    needs = NeedInput(many=True, min_length=1, max_length=100, required=False)
    funding = FundingInput(allow_null=True, required=False)
    public_contacts = ContactInput(many=True, min_length=1, max_length=50, required=False)
    expected_version = VersionField()


class OpportunitiesQuery(PageQuerySerializer):
    q = TextField(max_length=200, required=False)
    area = TextField(max_length=150, required=False)
    funded = QueryBooleanField(required=False)
    ordering = serializers.ChoiceField(choices=("-published_at",), required=False)


class PublicOpportunitiesView(PublicCaseView):
    query_serializer_class = OpportunitiesQuery

    def get(self, request):
        return self.run(opportunities.search, **self.validated_query)


class PublicOpportunityView(PublicCaseView):
    def get(self, request, opportunity_id):
        return self.run(opportunities.public_detail, opportunity_id=opportunity_id)


class ManagedOpportunitiesView(ListCreateView):
    input_serializer_class = OpportunityInput

    def get(self, request, organization_id=None):
        return self.run(
            opportunities.managed_list, organization_id=organization_id, **self.validated_query
        )

    def post(self, request, organization_id=None):
        return self.run(
            opportunities.publish, organization_id=organization_id, **self.validated_input
        )


class ManagedOpportunityView(CaseView):
    input_serializer_class = OpportunityPatchInput

    def get(self, request, opportunity_id, organization_id=None):
        return self.run(
            opportunities.managed_detail,
            opportunity_id=opportunity_id,
            organization_id=organization_id,
        )

    def patch(self, request, opportunity_id, organization_id=None):
        return self.run(
            opportunities.edit,
            opportunity_id=opportunity_id,
            organization_id=organization_id,
            **self.validated_input,
        )


class OpportunityTransitionView(CaseView):
    input_serializer_class = VersionInput
    transition = None

    def post(self, request, opportunity_id, organization_id=None):
        return self.run(
            opportunities.change_validity,
            action=self.transition,
            opportunity_id=opportunity_id,
            organization_id=organization_id,
            **self.validated_input,
        )


class OpportunityHistoryView(PageView):
    def get(self, request, opportunity_id, organization_id=None):
        return self.run(
            opportunities.history,
            opportunity_id=opportunity_id,
            organization_id=organization_id,
            **self.validated_query,
        )


class EventInput(JSONSerializer):
    event_date = serializers.DateField(input_formats=["iso-8601"])
    start_time = serializers.RegexField(
        r"^([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]$", max_length=8, allow_null=True
    )
    time_zone = TextField(max_length=64)
    mode = serializers.ChoiceField(choices=("in_person", "online", "hybrid"))
    venue = TextField(max_length=5000, allow_null=True)
    participation_url = serializers.URLField(max_length=2000, allow_null=True)
    contact = ContactInput(allow_null=True)

    def validate_time_zone(self, value):
        if value not in available_timezones():
            raise serializers.ValidationError("Elige una zona horaria válida.")
        return value

    def validate_participation_url(self, value):
        # URLField admite también ftp; el contrato limita la vía externa a la web.
        if value is not None and not value.lower().startswith(("https://", "http://")):
            raise serializers.ValidationError("El enlace debe comenzar por https:// o http://.")
        return value

    def validate(self, data):
        if not data["participation_url"] and not data["contact"]:
            raise serializers.ValidationError(
                {"participation_url": ["Indica un enlace o un contacto para participar."]}
            )
        if data["mode"] != "online" and not data["venue"]:
            raise serializers.ValidationError({"venue": ["Indica el lugar del evento."]})
        return data


class PublicationInput(JSONSerializer):
    kind = serializers.ChoiceField(choices=("news", "event"))
    title = TextField(max_length=200)
    body = TextField(max_length=10000)
    event = EventInput(allow_null=True)

    def validate(self, data):
        if (data["kind"] == "event") is not (data["event"] is not None):
            raise serializers.ValidationError(
                {"event": ["Los datos del evento no corresponden al tipo de publicación."]}
            )
        return data


class PublicationReplaceInput(PublicationInput):
    expected_version = VersionField()


class PublicationsQuery(PageQuerySerializer):
    kind = serializers.ChoiceField(choices=("news", "event"), required=False)
    q = TextField(max_length=200, required=False)


class PublicPublicationsView(PublicCaseView):
    query_serializer_class = PublicationsQuery

    def get(self, request):
        return self.run(publications.search, **self.validated_query)


class PublicPublicationView(PublicCaseView):
    def get(self, request, publication_id):
        return self.run(publications.public_detail, publication_id=publication_id)


class ManagedPublicationsView(ListCreateView):
    input_serializer_class = PublicationInput

    def get(self, request, organization_id=None):
        return self.run(
            publications.managed_list, organization_id=organization_id, **self.validated_query
        )

    def post(self, request, organization_id=None):
        return self.run(
            publications.publish, organization_id=organization_id, **self.validated_input
        )


class ManagedPublicationView(CaseView):
    input_serializer_class = PublicationReplaceInput

    def get(self, request, publication_id, organization_id=None):
        return self.run(
            publications.managed_detail,
            publication_id=publication_id,
            organization_id=organization_id,
        )

    def put(self, request, publication_id, organization_id=None):
        return self.run(
            publications.replace,
            publication_id=publication_id,
            organization_id=organization_id,
            **self.validated_input,
        )


class PublicationWithdrawView(CaseView):
    input_serializer_class = VersionInput

    def post(self, request, publication_id, organization_id=None):
        return self.run(
            publications.withdraw,
            publication_id=publication_id,
            organization_id=organization_id,
            **self.validated_input,
        )


class TargetInput(JSONSerializer):
    kind = serializers.ChoiceField(choices=("opportunity", "publication"))
    id = serializers.UUIDField()


class HighlightInput(JSONSerializer):
    target = TargetInput()


class HighlightsView(ListCreateView):
    input_serializer_class = HighlightInput

    def get(self, request):
        return self.run(publications.highlights, **self.validated_query)

    def post(self, request):
        return self.run(publications.highlight, **self.validated_input)


class HighlightRevokeView(CaseView):
    input_serializer_class = ReasonInput

    def post(self, request, highlight_id):
        return self.run(
            publications.revoke_highlight, highlight_id=highlight_id, **self.validated_input
        )
