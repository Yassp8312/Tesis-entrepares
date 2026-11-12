"""Origen tras CSRF y antes de autenticación/JSON; sujeto tras validar entrada."""

from io import BytesIO

from rest_framework.exceptions import Throttled

from api.errors import ApiProblem
from application.identity.attempt_limits import admit_source, admit_subject
from config.identity_limits import client_network, limit_configuration
from modules.identity.contracts.attempt_limits import AttemptLimitsUnavailable


def _enforce(callback, **kwargs):
    try:
        decision = callback(**kwargs)
    except AttemptLimitsUnavailable:
        raise ApiProblem("SERVICE_UNAVAILABLE") from None
    if not decision.allowed:
        raise Throttled(wait=decision.retry_after)


def before_identity_input(view, request):
    flow = getattr(view, "identity_rate_flow", None)
    if request.method != "POST" or flow is None:
        return
    try:
        configuration = limit_configuration()
        network = client_network(
            remote_addr=request.META.get("REMOTE_ADDR"),
            forwarded_for=request.META.get("HTTP_X_FORWARDED_FOR"),
            configuration=configuration,
        )
        if flow not in configuration.rules:
            raise AttemptLimitsUnavailable()
    except AttemptLimitsUnavailable:
        raise ApiProblem("POLICY_NOT_CONFIGURED") from None
    view.identity_admission = (flow, network, configuration)
    _enforce(admit_source, flow=flow, network=network, configuration=configuration)
    raw = request._request
    try:
        size = int(raw.META.get("CONTENT_LENGTH") or 0)
        if not 0 <= size <= 65536:
            raise ValueError
    except (ValueError, TypeError):
        raise ApiProblem("VALIDATION_ERROR") from None
    # Leer como máximo 64 KiB + 1 antes incluso del CSRF adicional que hace
    # SessionAuthentication: DRF puede analizar JSON al consultar request.POST.
    if hasattr(raw, "_body"):
        body = raw._body
    else:
        if raw._read_started:
            raise ApiProblem("VALIDATION_ERROR")
        body = raw.read(65537)
    if len(body) > 65536:
        raise ApiProblem("VALIDATION_ERROR")
    raw._body = body
    raw._stream = BytesIO(body)


def after_identity_input(view, request):
    admission = getattr(view, "identity_admission", None)
    if admission is None:
        return
    flow, network, configuration = admission
    kind = configuration.rules[flow][4]
    if kind == "account":
        if not request.user.is_authenticated:
            raise ApiProblem("AUTH_REQUIRED")
        subject = str(request.user.pk)
    elif kind == "token":
        subject = view.validated_input["token"]
    else:
        field = "claimed_email" if flow == "recovery_request" else "email"
        subject = view.validated_input[field].strip().casefold()
    _enforce(
        admit_subject, flow=flow, network=network, subject=subject, configuration=configuration
    )
