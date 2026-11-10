"""Firma nativa de Django con finalidad y versiones explícitas, sin claves de BD."""

from dataclasses import dataclass, field
from types import MappingProxyType
from uuid import UUID

from django.core import signing

from modules.identity.contracts.confirmation import (
    ConfirmationClaims,
    ConfirmationData,
    ConfirmationUnavailable,
    InvalidConfirmation,
)
from modules.identity.contracts.registration import EmailConfirmationPolicy


@dataclass(frozen=True, slots=True)
class ConfirmationSigningKey:
    version: str
    secret: str = field(repr=False)


class ConfirmationSigner:
    """La expiración se contrasta bajo bloqueo con el reloj del caso, no al decodificar."""

    def __init__(self, *, keys: tuple[ConfirmationSigningKey, ...], active_version: str):
        try:
            if type(keys) is not tuple or not keys:
                raise ValueError
            for item in keys:
                if type(item) is not ConfirmationSigningKey:
                    raise ValueError
                EmailConfirmationPolicy(key_version=item.version)
                if type(item.secret) is not str or len(item.secret) < 32:
                    raise ValueError
            registry = {item.version: item.secret for item in keys}
            if len(registry) != len(keys) or active_version not in registry:
                raise ValueError
        except (TypeError, ValueError):
            raise ConfirmationUnavailable() from None
        self._keys = MappingProxyType(registry)
        self.active_version = active_version

    @property
    def versions(self):
        return frozenset(self._keys)

    def _signer(self, version):
        if version not in self._keys:
            raise InvalidConfirmation()
        return signing.Signer(
            key=self._keys[version],
            salt="entrepares.identity.email_confirmation." + version,
            fallback_keys=(),
        )

    def issue(self, data: ConfirmationData) -> str:
        if (
            type(data) is not ConfirmationData
            or data.purpose != "email_confirmation"
            or data.consumed_at is not None
            or data.invalidated_at is not None
        ):
            raise InvalidConfirmation()
        payload = {
            "challenge_id": str(data.challenge_id),
            "account_id": str(data.account_id),
            "email": data.email_snapshot,
            "purpose": data.purpose,
            "expires_at": data.expires_at.isoformat(),
            "key_version": data.key_version,
        }
        # ':' no pertenece a las versiones admitidas. Sin compresión ni fallback implícito.
        return data.key_version + ":" + self._signer(data.key_version).sign_object(payload)

    def verify(self, token: str) -> ConfirmationClaims:
        try:
            if type(token) is not str or not 1 <= len(token) <= 4096:
                raise ValueError
            version, signed = token.split(":", 1)
            payload = self._signer(version).unsign_object(signed)
            if (
                type(payload) is not dict
                or set(payload)
                != {"challenge_id", "account_id", "email", "purpose", "expires_at", "key_version"}
                or any(type(value) is not str for value in payload.values())
                or payload["purpose"] != "email_confirmation"
                or payload["key_version"] != version
                or not 1 <= len(payload["email"]) <= 254
                or not 1 <= len(payload["expires_at"]) <= 40
            ):
                raise ValueError
            return ConfirmationClaims(
                UUID(payload["challenge_id"]),
                UUID(payload["account_id"]),
                payload["expires_at"],
                version,
                payload["email"],
            )
        except (ValueError, TypeError, KeyError, UnicodeError, signing.BadSignature):
            raise InvalidConfirmation() from None
