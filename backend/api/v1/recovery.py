"""Bases API010/095–097; identity_routes añade admisión y sesión de los revisores."""

from rest_framework import serializers
from rest_framework.exceptions import ErrorDetail, ValidationError
from rest_framework.response import Response

from api.context import operation_context
from api.errors import ApiProblem
from api.serializers import JSONSerializer, PageQuerySerializer
from api.views import JSONAPIView
from application.identity import recovery
from config.password_reset import password_reset_origin, password_reset_signer
from config.recovery import recovery_protocol
from config.session_gateway import DjangoSessionGateway
from modules.identity.contracts.password_reset import PasswordResetUnavailable
from modules.identity.contracts.recovery import RecoveryFailure
from modules.identity.contracts.registration import RegistrationInputError


class TextField(serializers.CharField):
    def to_internal_value(self, data):
        if type(data) is not str:
            self.fail("invalid")
        return super().to_internal_value(data)


class EmailField(serializers.EmailField):
    def to_internal_value(self, data):
        if type(data) is not str:
            self.fail("invalid")
        return super().to_internal_value(data)


class RecoveryInput(JSONSerializer):
    claimed_email = EmailField(max_length=254, allow_blank=False)
    reply_contact = EmailField(max_length=254, allow_blank=False)
    statement = TextField(max_length=5000, allow_blank=False)


class RecoveryDecisionInput(JSONSerializer):
    decision = serializers.ChoiceField(choices=("approved", "rejected"))
    reason = TextField(max_length=5000, allow_blank=False)


def record_payload(record):
    # Proyección contractual cerrada; no es un volcado del ORM.
    return {
        "id": str(record.id),
        "claimed_email": record.claimed_email,
        "account_id": str(record.account_id) if record.account_id else None,
        "reply_contact": record.reply_contact,
        "statement": record.statement,
        "status": record.status,
        "decided_by": str(record.decided_by) if record.decided_by else None,
        "decided_at": record.decided_at.isoformat() if record.decided_at else None,
        "decision_reason": record.decision_reason,
        "created_at": record.created_at.isoformat(),
    }


def _failure(error):
    if isinstance(error, RecoveryFailure):
        return ApiProblem(error.code)
    if isinstance(error, PasswordResetUnavailable):
        return ApiProblem("POLICY_NOT_CONFIGURED")
    return ValidationError(
        {issue.field: [ErrorDetail("Revisa este dato.", code=issue.code)] for issue in error.issues}
    )


class RecoveryRequestView(JSONAPIView):
    authentication_classes = []
    input_serializer_class = RecoveryInput

    def post(self, request):
        try:
            message = recovery.submit_recovery(
                **self.validated_input,
                operation=operation_context(request),
            )
        except RegistrationInputError as error:
            raise _failure(error) from None
        return Response({"message": message}, status=202)


class RecoveryReviewView(JSONAPIView):
    authentication_classes = []

    def review_arguments(self, request):
        reviewer_id = DjangoSessionGateway(request._request).current_account_id()
        if reviewer_id is None:
            raise ApiProblem("AUTH_REQUIRED")
        return {
            "reviewer_id": reviewer_id,
            "protocol": recovery_protocol(),
            "operation": operation_context(request),
        }


class RecoveryQueueView(RecoveryReviewView):
    query_serializer_class = PageQuerySerializer

    def get(self, request):
        try:
            result = recovery.review_queue(**self.review_arguments(request), **self.validated_query)
        except RecoveryFailure as error:
            raise _failure(error) from None
        return Response(
            {
                "count": result.count,
                "page": result.page,
                "page_size": result.page_size,
                "results": [record_payload(item) for item in result.results],
            }
        )


class RecoveryDetailView(RecoveryReviewView):
    def get(self, request, request_id):
        try:
            result = recovery.review_detail(request_id=request_id, **self.review_arguments(request))
        except RecoveryFailure as error:
            raise _failure(error) from None
        return Response(record_payload(result))


class RecoveryDecisionView(RecoveryReviewView):
    input_serializer_class = RecoveryDecisionInput

    def post(self, request, request_id):
        try:
            arguments = self.review_arguments(request)
            signer = None
            if self.validated_input["decision"] == "approved":
                password_reset_origin()
                signer = password_reset_signer()
            result = recovery.decide_recovery(
                request_id=request_id,
                **self.validated_input,
                **arguments,
                signer=signer,
            )
        except (RecoveryFailure, PasswordResetUnavailable, RegistrationInputError) as error:
            raise _failure(error) from None
        return Response(record_payload(result))
