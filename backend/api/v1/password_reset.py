"""Bases API008/009 cerradas; identity_routes publica sus variantes limitadas."""

from rest_framework import serializers
from rest_framework.exceptions import ErrorDetail, ValidationError
from rest_framework.response import Response

from api.context import operation_context
from api.errors import ApiProblem
from api.serializers import JSONSerializer
from api.v1.confirmation import TokenInput
from api.v1.identity import PUBLIC_PASSWORD_ERRORS, PasswordInputField
from api.views import JSONAPIView
from application.identity.password_reset import consume_password_reset, request_password_reset
from config.password_reset import password_reset_origin, password_reset_signer
from modules.identity.contracts.password_reset import InvalidPasswordReset, PasswordResetUnavailable
from modules.identity.contracts.registration import RegistrationInputError


class PasswordResetInput(JSONSerializer):
    email = serializers.EmailField(max_length=254, allow_blank=False)


class PasswordResetConsumeInput(TokenInput):
    new_password = PasswordInputField(
        max_length=128, allow_blank=False, trim_whitespace=False, write_only=True
    )

    def validate_token(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "Abre un enlace de restablecimiento válido.", code="blank"
            )
        return value

    def validate_new_password(self, value):
        if not value.strip():
            raise serializers.ValidationError("Escribe una contraseña.", code="blank")
        return value


def _input_problem(error):
    fields = {}
    for issue in error.issues:
        message = (
            PUBLIC_PASSWORD_ERRORS.get(issue.code, "La contraseña no cumple la política.")
            if issue.field == "new_password"
            else "Revisa el correo electrónico."
        )
        fields.setdefault(issue.field, []).append(ErrorDetail(message, code=issue.code))
    return ValidationError(fields)


class PasswordResetRequestView(JSONAPIView):
    authentication_classes = []
    input_serializer_class = PasswordResetInput

    def post(self, request):
        try:
            password_reset_origin()
            message = request_password_reset(
                **self.validated_input,
                signer=password_reset_signer(),
                operation=operation_context(request),
            )
        except PasswordResetUnavailable:
            raise ApiProblem("POLICY_NOT_CONFIGURED") from None
        except RegistrationInputError as error:
            raise _input_problem(error) from None
        return Response({"message": message}, status=202)


class PasswordResetConsumeView(JSONAPIView):
    authentication_classes = []
    input_serializer_class = PasswordResetConsumeInput

    def post(self, request):
        try:
            consume_password_reset(
                **self.validated_input,
                signer=password_reset_signer(),
                operation=operation_context(request),
            )
        except PasswordResetUnavailable:
            raise ApiProblem("POLICY_NOT_CONFIGURED") from None
        except InvalidPasswordReset:
            raise ApiProblem("STATE_CONFLICT") from None
        except RegistrationInputError as error:
            raise _input_problem(error) from None
        return Response(status=204)
