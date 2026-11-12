"""API011 público para sesiones autenticadas; proyección cerrada sin caché."""

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from api.context import operation_context
from api.errors import ApiProblem
from api.views import JSONAPIView
from application.access_state import current_access_state
from application.identity.sessions import SessionRequired
from config.access_state import access_projection_policy
from config.session_gateway import DjangoSessionGateway
from modules.access.contracts.projection import AccessStateUnavailable


class OwnAccessStateView(JSONAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request._request.body:
            raise ApiProblem("VALIDATION_ERROR")
        try:
            result = current_access_state(
                gateway=DjangoSessionGateway(request._request),
                policy=access_projection_policy(),
                operation=operation_context(request),
            )
        except SessionRequired:
            raise ApiProblem("AUTH_REQUIRED") from None
        except AccessStateUnavailable as error:
            raise ApiProblem(error.code) from None
        return Response(
            {
                "personal_verified": result.personal_verified,
                "personal_capabilities": list(result.personal_capabilities),
                "organization_contexts": [
                    {
                        "organization_id": str(row.organization_id),
                        "name": row.name,
                        "representation_id": str(row.representation_id),
                        "capabilities": list(row.capabilities),
                    }
                    for row in result.organization_contexts
                ],
                "restriction_summary": list(result.restriction_summary),
            }
        )
