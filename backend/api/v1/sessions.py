"""API001/003/004/005; el login permanece cerrado hasta límites SP03-T09."""

from django.middleware.csrf import get_token
from rest_framework import serializers
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated
from rest_framework.response import Response

from api.context import operation_context
from api.errors import ApiProblem
from api.v1.identity import RegisterInput
from api.views import JSONAPIView
from application.identity import sessions
from config.session_gateway import DjangoSessionGateway


def account_payload(account):
    return {
        "id": str(account.account_id),
        "email": account.email,
        "email_confirmed": account.email_confirmed,
        "personal_verified": account.personal_verified,
    }


def mutation_gateway(request):
    if not getattr(request._request, "entrepares_session_transaction", False):
        raise ApiProblem("POLICY_NOT_CONFIGURED")
    return DjangoSessionGateway(request._request)


class SameOriginBootstrap(BasePermission):
    def has_permission(self, request, view):
        raw = request._request
        expected_origin = f"{raw.scheme}://{raw.get_host()}"
        origin = request.headers.get("Origin")
        fetch_site = request.headers.get("Sec-Fetch-Site")
        return (origin is None or origin == expected_origin) and fetch_site in (
            None,
            "same-origin",
            "none",
        )


class CsrfBootstrapView(JSONAPIView):
    authentication_classes = []
    permission_classes = [SameOriginBootstrap]

    def get(self, request):
        return Response({"csrf_token": get_token(request._request)})


class LoginInput(RegisterInput):
    def validate_password(self, value):
        if not value.strip():
            raise serializers.ValidationError("Escribe una contraseña.", code="blank")
        return value


class LoginView(JSONAPIView):
    # Conserva la denegación predeterminada; habilitación anónima solo en pruebas
    # hasta configurar los límites compartidos, sin cambiar la semántica del caso.
    input_serializer_class = LoginInput
    authentication_classes = []
    session_mutation = True

    def post(self, request):
        try:
            account = sessions.login(
                **self.validated_input,
                gateway=mutation_gateway(request),
                operation=operation_context(request),
            )
        except (sessions.InvalidCredentials, sessions.SessionRequired):
            raise ApiProblem("FORBIDDEN") from None
        return Response(
            {
                "account": account_payload(account),
                "csrf_token": get_token(request._request),
            }
        )


class LogoutView(JSONAPIView):
    # Una sesión vencida/inactiva no impide descartar la cookie actual con CSRF.
    authentication_classes = []
    permission_classes = [AllowAny]
    session_mutation = True

    def post(self, request):
        sessions.logout(gateway=mutation_gateway(request), operation=operation_context(request))
        return Response(status=204)


class AccountSelfView(JSONAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            account = sessions.current_account(
                gateway=DjangoSessionGateway(request._request), operation=operation_context(request)
            )
        except sessions.SessionRequired:
            raise ApiProblem("AUTH_REQUIRED") from None
        return Response(account_payload(account))
