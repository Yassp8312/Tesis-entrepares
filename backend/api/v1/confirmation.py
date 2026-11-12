"""Bases API006/007 cerradas; identity_routes añade permisos y límites compartidos."""

from dataclasses import asdict

from rest_framework import serializers
from rest_framework.response import Response

from api.context import operation_context
from api.errors import ApiProblem
from api.serializers import JSONSerializer
from api.v1.identity import PasswordInputField
from api.views import JSONAPIView
from application.identity.confirmation import consume_email_confirmation, request_email_confirmation
from config.email_confirmation import (
    confirmation_origin,
    confirmation_signer,
    domain_procedure_reference,
)
from config.session_gateway import DjangoSessionGateway
from modules.identity.contracts.confirmation import ConfirmationUnavailable, InvalidConfirmation


class TokenInput(JSONSerializer):
    token = PasswordInputField(
        max_length=4096, allow_blank=False, trim_whitespace=False, write_only=True
    )

    def validate_token(self, value):
        if not value.strip():
            raise serializers.ValidationError("Escribe el código de confirmación.", code="blank")
        return value


class EmailConfirmationRequestView(JSONAPIView):
    def post(self, request):
        account_id = DjangoSessionGateway(request._request).current_account_id()
        if account_id is None:
            raise ApiProblem("AUTH_REQUIRED")
        try:
            confirmation_origin()
            message = request_email_confirmation(
                account_id=account_id,
                signer=confirmation_signer(),
                operation=operation_context(request),
            )
        except ConfirmationUnavailable:
            raise ApiProblem("POLICY_NOT_CONFIGURED") from None
        except InvalidConfirmation:
            raise ApiProblem("STATE_CONFLICT") from None
        return Response({"message": message}, status=202)


class EmailConfirmationConsumeView(JSONAPIView):
    authentication_classes = []
    input_serializer_class = TokenInput

    def post(self, request):
        try:
            result = consume_email_confirmation(
                **self.validated_input,
                signer=confirmation_signer(),
                operation=operation_context(request),
                domain_procedure_reference=domain_procedure_reference(),
            )
        except ConfirmationUnavailable:
            raise ApiProblem("POLICY_NOT_CONFIGURED") from None
        except InvalidConfirmation:
            raise ApiProblem("STATE_CONFLICT") from None
        return Response(asdict(result))
