"""API076–087 y API098–101: reportes, medidas, revisión e historial autorizado."""

from rest_framework import serializers

from api.cases import CaseView, PageView
from api.fields import ReasonInput, TextField
from api.serializers import JSONSerializer, PageQuerySerializer
from api.v1.content import TargetInput
from application import moderation


class ReportInput(ReasonInput):
    target = TargetInput()


class ReportCreateView(CaseView):
    input_serializer_class = ReportInput
    success_status = 201

    def post(self, request):
        return self.run(moderation.report, **self.validated_input)


class OwnReportsView(PageView):
    def get(self, request):
        return self.run(moderation.own_reports, **self.validated_query)


class ReportQueueView(PageView):
    def get(self, request):
        return self.run(moderation.report_queue, **self.validated_query)


class ReportDetailView(CaseView):
    def get(self, request, report_id):
        return self.run(moderation.report_detail, report_id=report_id)


class RestrictionInput(JSONSerializer):
    capability_code = TextField(max_length=80)
    context_kind = serializers.ChoiceField(choices=("personal", "organization", "both"))


class MeasureInput(JSONSerializer):
    """Advertencia y bloqueo son formas cerradas distintas del mismo contrato."""

    kind = serializers.ChoiceField(choices=("warning", "ban"))
    account_id = serializers.UUIDField()
    note = TextField(max_length=5000, allow_null=True)
    ends_at = serializers.DateTimeField(allow_null=True, required=False)
    restrictions = RestrictionInput(many=True, min_length=1, max_length=100, required=False)

    def validate(self, data):
        ban = data["kind"] == "ban"
        errors = {
            name: ["Este dato es obligatorio." if ban else "Una advertencia no admite este dato."]
            for name in ("ends_at", "restrictions")
            if (name in data) is not ban
        }
        if errors:
            raise serializers.ValidationError(errors)
        return data


class ReportDecisionInput(ReasonInput):
    outcome = serializers.ChoiceField(choices=("violation", "no_violation"))
    content_action = serializers.ChoiceField(choices=("none", "hide", "remove"))
    measures = MeasureInput(many=True, max_length=10)

    def validate(self, data):
        if data["outcome"] == "no_violation" and (
            data["content_action"] != "none" or data["measures"]
        ):
            raise serializers.ValidationError(
                {"outcome": ["Sin infracción no se oculta contenido ni se aplican medidas."]}
            )
        return data


class ReportDecisionView(CaseView):
    input_serializer_class = ReportDecisionInput

    def post(self, request, report_id):
        return self.run(moderation.decide_report, report_id=report_id, **self.validated_input)


class HiddenContentQuery(PageQuerySerializer):
    kind = serializers.ChoiceField(choices=("opportunity", "publication"), required=False)


class HiddenContentView(PageView):
    query_serializer_class = HiddenContentQuery

    def get(self, request):
        return self.run(moderation.hidden_content, **self.validated_query)


class HiddenContentRestoreView(CaseView):
    input_serializer_class = ReportInput

    def post(self, request):
        return self.run(moderation.restore_content, **self.validated_input)


class OwnMeasuresView(PageView):
    def get(self, request):
        return self.run(moderation.own_measures, **self.validated_query)


class OwnMeasureView(CaseView):
    def get(self, request, measure_id):
        return self.run(moderation.own_measure, measure_id=measure_id)


class ReviewRequestView(CaseView):
    input_serializer_class = ReasonInput
    success_status = 201

    def post(self, request, measure_id):
        return self.run(moderation.request_review, measure_id=measure_id, **self.validated_input)


class OwnReviewsView(PageView):
    def get(self, request):
        return self.run(moderation.own_reviews, **self.validated_query)


class ReviewQueueView(PageView):
    def get(self, request):
        return self.run(moderation.review_queue, **self.validated_query)


class ReviewDetailView(CaseView):
    def get(self, request, request_id):
        return self.run(moderation.review_detail, request_id=request_id)


class ReviewDecisionInput(ReasonInput):
    outcome = serializers.ChoiceField(choices=("upheld", "revoked", "replaced"))
    replacement = MeasureInput(allow_null=True)

    def validate(self, data):
        if (data["outcome"] == "replaced") is not (data["replacement"] is not None):
            raise serializers.ValidationError(
                {"replacement": ["Solo una sustitución incluye una medida nueva."]}
            )
        return data


class ReviewDecisionView(CaseView):
    input_serializer_class = ReviewDecisionInput

    def post(self, request, request_id):
        return self.run(moderation.decide_review, request_id=request_id, **self.validated_input)


class AuditQuery(PageQuerySerializer):
    resource_id = serializers.UUIDField(required=False)
    action_code = TextField(max_length=80, required=False)


class AuditEventsView(PageView):
    query_serializer_class = AuditQuery

    def get(self, request):
        return self.run(moderation.audit_events, **self.validated_query)


class AuditEventView(CaseView):
    def get(self, request, audit_event_id):
        return self.run(moderation.audit_event, audit_event_id=audit_event_id)
