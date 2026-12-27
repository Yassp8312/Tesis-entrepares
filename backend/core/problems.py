"""Rechazo de negocio con código cerrado; nunca transporta datos privados ni SQL."""

CODES = frozenset(
    {
        "AUTH_REQUIRED",
        "FORBIDDEN",
        "NOT_FOUND",
        "STATE_CONFLICT",
        "VERSION_CONFLICT",
        "VALIDATION_ERROR",
        "POLICY_NOT_CONFIGURED",
        "SERVICE_UNAVAILABLE",
    }
)


class Problem(Exception):
    """`issues` contiene ternas (campo, código, mensaje) preparadas para la persona."""

    def __init__(self, code, *issues):
        if code not in CODES:
            raise ValueError("Se requiere un código de rechazo conocido.")
        self.code = code
        self.issues = tuple(issues)
        super().__init__(code)


def invalid(path, code, message):
    return Problem("VALIDATION_ERROR", (path, code, message))
