"""Adaptadores publicados con permisos explícitos y admisión compartida obligatoria."""

from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated

from api.errors import ApiProblem
from api.v1.confirmation import EmailConfirmationConsumeView, EmailConfirmationRequestView
from api.v1.identity import RegistrationView
from api.v1.password_reset import PasswordResetConsumeView, PasswordResetRequestView
from api.v1.recovery import (
    RecoveryDecisionView,
    RecoveryDetailView,
    RecoveryQueueView,
    RecoveryRequestView,
)
from api.v1.sessions import LoginView
from config.email_confirmation import confirmation_origin, confirmation_signer
from modules.identity.contracts.confirmation import ConfirmationUnavailable
from modules.identity.contracts.registration import EmailConfirmationPolicy


class PublicRegistration(RegistrationView):
    permission_classes = [AllowAny]
    identity_rate_flow = "register"

    def post(self, request):
        try:
            confirmation_origin()
            self.registration_policy = EmailConfirmationPolicy(
                key_version=confirmation_signer().active_version
            )
        except ConfirmationUnavailable:
            raise ApiProblem("POLICY_NOT_CONFIGURED") from None
        return super().post(request)


class PublicLogin(LoginView):
    permission_classes = [AllowAny]
    identity_rate_flow = "login"


class PublicConfirmationRequest(EmailConfirmationRequestView):
    permission_classes = [IsAuthenticated]
    identity_rate_flow = "confirmation_request"


class PublicConfirmationConsume(EmailConfirmationConsumeView):
    permission_classes = [AllowAny]
    identity_rate_flow = "confirmation_consume"


class PublicResetRequest(PasswordResetRequestView):
    permission_classes = [AllowAny]
    identity_rate_flow = "reset_request"


class PublicResetConsume(PasswordResetConsumeView):
    permission_classes = [AllowAny]
    identity_rate_flow = "reset_consume"


class PublicRecoveryRequest(RecoveryRequestView):
    permission_classes = [AllowAny]
    identity_rate_flow = "recovery_request"


class AuthorizedRecoveryQueue(RecoveryQueueView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]


class AuthorizedRecoveryDetail(RecoveryDetailView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]


class AuthorizedRecoveryDecision(RecoveryDecisionView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]
    identity_rate_flow = "recovery_decision"
