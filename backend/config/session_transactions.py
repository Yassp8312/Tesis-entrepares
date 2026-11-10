"""Incluye el guardado de SessionMiddleware y la auditoría en el mismo commit."""

from django.conf import settings
from django.contrib.sessions.middleware import SessionMiddleware
from django.db import transaction
from django.urls import Resolver404, resolve

from api.errors import json_error, log_unexpected


def is_session_mutation(request):
    if request.method != "POST" or not request.path_info.startswith("/api/"):
        return False
    try:
        match = resolve(request.path_info, urlconf=getattr(request, "urlconf", None))
    except Resolver404:
        return False
    return getattr(getattr(match.func, "cls", None), "session_mutation", False) is True


class AtomicSessionMiddleware(SessionMiddleware):
    async_capable = False

    def __call__(self, request):
        if not is_session_mutation(request):
            return super().__call__(request)
        if settings.SESSION_ENGINE != "django.contrib.sessions.backends.db":
            return json_error(request, "POLICY_NOT_CONFIGURED")
        try:
            # super incluye process_request, vista, CsrfViewMiddleware y el
            # guardado/cookie nativos de process_response, antes del commit.
            with transaction.atomic():
                request.entrepares_session_transaction = True
                response = super().__call__(request)
                if response.status_code >= 400:
                    transaction.set_rollback(True)
                    # Ni una mutación fallida ni un CSRF inválido deben sustituir
                    # la sesión o secreto CSRF que el navegador ya tenía.
                    response.cookies.pop(settings.SESSION_COOKIE_NAME, None)
                    response.cookies.pop(settings.CSRF_COOKIE_NAME, None)
                return response
        except Exception as error:
            # No dejar que el reporte genérico incluya parámetros de Session.save.
            log_unexpected(request, error)
            return json_error(request, "INTERNAL_ERROR")
        finally:
            request.entrepares_session_transaction = False
