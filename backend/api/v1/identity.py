"""Adaptador API002 preparado; publicación pendiente de CSRF/límites SP03-T03/T09."""

from rest_framework import serializers
from rest_framework.exceptions import ErrorDetail, ValidationError
from rest_framework.response import Response

from api.context import operation_context
from api.serializers import JSONSerializer
from api.views import JSONAPIView
from application.identity.registration import register_account
from modules.identity.contracts.registration import EmailConfirmationPolicy, RegistrationInputError

PUBLIC_PASSWORD_ERRORS = {
    "password_too_short": "La contraseña es demasiado corta para la política actual.",
    "password_too_similar": "La contraseña es demasiado parecida a tus datos personales.",
    "password_too_common": "Elige una contraseña menos común.",
    "password_entirely_numeric": "La contraseña no puede contener solo números.",
    "password_policy": "La contraseña no cumple la política actual.",
    "blank": "Escribe una contraseña que no esté formada solo por espacios.",
    "max_length": "La contraseña admite hasta 128 caracteres.",
    "invalid": "La contraseña debe ser un texto.",
}


class PasswordInputField(serializers.CharField):
    def to_internal_value(self, data):
        if type(data) is not str:
            self.fail("invalid")
        return super().to_internal_value(data)


class RegisterInput(JSONSerializer):
    email = serializers.EmailField(max_length=254, allow_blank=False)
    password = PasswordInputField(
        max_length=128, allow_blank=False, trim_whitespace=False, write_only=True
    )


class RegistrationView(JSONAPIView):
    # Conserva DenyUnconfiguredAccess: la subclase de pruebas es la única que
    # declara acceso anónimo. No se incorpora esta vista a urlpatterns todavía.
    input_serializer_class = RegisterInput
    registration_policy = EmailConfirmationPolicy()

    def post(self, request):
        try:
            receipt = register_account(
                **self.validated_input,
                operation=operation_context(request),
                policy=self.registration_policy,
            )
        except RegistrationInputError as error:
            fields = {}
            for issue in error.issues:
                message = (
                    PUBLIC_PASSWORD_ERRORS.get(issue.code, "La contraseña no cumple la política.")
                    if issue.field == "password"
                    else "Revisa el correo electrónico."
                )
                fields.setdefault(issue.field, []).append(ErrorDetail(message, code=issue.code))
            raise ValidationError(fields) from None
        return Response({"message": receipt.message}, status=202)
