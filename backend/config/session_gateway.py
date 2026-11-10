"""Puente de infraestructura: conserva usuarios ORM dentro de Django/config."""

from uuid import UUID

from django.contrib import auth
from django.db import connection


class DjangoSessionGateway:
    def __init__(self, request):
        self._request = request
        self._candidate = None

    def authenticate(self, *, email: str, password: str) -> UUID | None:
        self._candidate = auth.authenticate(self._request, email=email, password=password)
        return self._candidate.pk if self._candidate is not None else None

    def establish(self, *, account_id: UUID) -> None:
        self._require_atomic_mutation()
        if self._candidate is None or self._candidate.pk != account_id:
            raise ValueError("La sesión requiere el candidato autenticado del mismo puente.")
        previous = self._request.session.session_key
        auth.login(self._request, self._candidate)
        # Django ya rota para anónimo/cambio de cuenta; repetir login de la misma
        # cuenta también debe cambiar el identificador según el contrato API003.
        if previous is not None and self._request.session.session_key == previous:
            self._request.session.cycle_key()

    def current_account_id(self) -> UUID | None:
        # DRF puede sustituir raw.user por AnonymousUser en una vista sin
        # autenticadores (logout). Se verifica la sesión con Django, no esa caché.
        user = auth.get_user(self._request)
        self._request.user = user
        return user.pk if user.is_authenticated else None

    def end(self) -> None:
        self._require_atomic_mutation()
        auth.logout(self._request)

    def _require_atomic_mutation(self):
        if not connection.in_atomic_block or not getattr(
            self._request, "entrepares_session_transaction", False
        ):
            raise RuntimeError("La sesión requiere el límite transaccional de infraestructura.")
