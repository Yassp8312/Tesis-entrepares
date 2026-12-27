"""Adaptación común de los casos: sesión, política, paginación y proyección JSON."""

from datetime import UTC, date, datetime, time
from decimal import Decimal
from uuid import UUID

from rest_framework.exceptions import ErrorDetail, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from api.context import operation_context
from api.errors import ApiProblem
from api.serializers import PageQuerySerializer
from api.views import JSONAPIView
from application.authority import Session
from config.policies import operational_policy
from core.paging import Page
from core.problems import Problem


def jsonable(value):
    """Convierte solo tipos conocidos; un objeto inesperado falla en vez de volcarse."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return value.strftime("%H:%M:%S")
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return {key: jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    raise TypeError("La proyección contiene un tipo no admitido.")


def raise_problem(problem):
    if problem.code == "VALIDATION_ERROR":
        detail = {}
        for path, code, message in problem.issues:
            detail.setdefault(path, []).append(ErrorDetail(message, code=code))
        raise ValidationError(detail or {"$": ["Los datos enviados no son válidos."]}) from None
    raise ApiProblem(problem.code) from None


class CaseView(JSONAPIView):
    """Toda vista exige sesión salvo declaración pública explícita."""

    permission_classes = [IsAuthenticated]
    success_status = 200
    identity_rate_flow = "business_write"
    body_limit = 1_048_576

    def initial(self, request, *args, **kwargs):
        if request.method in {"GET", "HEAD"} and request._request.body:
            raise ApiProblem("VALIDATION_ERROR")
        super().initial(request, *args, **kwargs)

    def case_session(self):
        user = self.request.user
        return Session(
            user.pk if user.is_authenticated else None,
            operational_policy(),
            operation_context(self.request),
        )

    def organization_header(self):
        raw = self.request.headers.get("X-Organization-ID")
        if raw is None:
            return None
        try:
            value = UUID(raw)
        except ValueError:
            value = None
        if value is None or str(value) != raw.lower():
            raise ApiProblem("VALIDATION_ERROR")
        return value

    def run(self, case, *args, **kwargs):
        try:
            result = case(self.case_session(), *args, **kwargs)
        except Problem as problem:
            raise_problem(problem)
        if isinstance(result, Page):
            result = {
                "count": result.count,
                "page": result.page,
                "page_size": result.page_size,
                "results": result.results,
            }
        status = self.success_status if self.request.method == "POST" else 200
        return Response(jsonable(result), status=status)


class PageView(CaseView):
    query_serializer_class = PageQuerySerializer


class ListCreateView(PageView):
    """GET paginado y POST de alta en la misma ruta, sin consulta en la mutación."""

    success_status = 201

    def initial(self, request, *args, **kwargs):
        if request.method == "POST":
            self.query_serializer_class = CaseView.query_serializer_class
        super().initial(request, *args, **kwargs)


class PublicCaseView(CaseView):
    permission_classes = [AllowAny]
