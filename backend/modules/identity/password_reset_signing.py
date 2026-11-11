"""Firma Django ligada a T02 y a la credencial mediante su generador nativo."""

from datetime import UTC
from types import MappingProxyType
from uuid import UUID

from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core import signing

from core.clock import as_utc
from modules.identity.contracts.confirmation import ConfirmationData
from modules.identity.contracts.password_reset import (
    InvalidPasswordReset,
    PasswordResetClaims,
    PasswordResetPolicy,
    PasswordResetUnavailable,
    ResetCredentials,
)
from modules.identity.signing import ConfirmationSigningKey


class _CredentialProof(PasswordResetTokenGenerator):
    def __init__(self, *, secret, version, now):
        super().__init__()
        self.secret = secret
        self.secret_fallbacks = ()
        self.key_salt = "entrepares.identity.password_reset.credentials." + version
        self.instant = as_utc(now).astimezone(UTC).replace(tzinfo=None)

    def _now(self):
        return self.instant


class PasswordResetSigner:
    def __init__(self, *, keys: tuple[ConfirmationSigningKey, ...], active_version: str):
        try:
            if type(keys) is not tuple or not keys:
                raise ValueError
            for item in keys:
                if type(item) is not ConfirmationSigningKey:
                    raise ValueError
                PasswordResetPolicy(key_version=item.version)
                if type(item.secret) is not str or len(item.secret) < 32:
                    raise ValueError
            registry = {item.version: item.secret for item in keys}
            if len(registry) != len(keys) or active_version not in registry:
                raise ValueError
        except (TypeError, ValueError):
            raise PasswordResetUnavailable() from None
        self._keys = MappingProxyType(registry)
        self.active_version = active_version

    @property
    def versions(self):
        return frozenset(self._keys)

    def _signer(self, version):
        if version not in self._keys:
            raise InvalidPasswordReset()
        return signing.Signer(
            key=self._keys[version],
            salt="entrepares.identity.password_reset." + version,
            fallback_keys=(),
        )

    def _proof(self, version, now):
        if version not in self._keys:
            raise InvalidPasswordReset()
        return _CredentialProof(secret=self._keys[version], version=version, now=now)

    def issue(self, data: ConfirmationData, credentials: ResetCredentials) -> str:
        if (
            type(data) is not ConfirmationData
            or type(credentials) is not ResetCredentials
            or data.purpose != "password_reset"
            or data.account_id != credentials.account_id
            or data.email_snapshot != credentials.email
            or data.consumed_at is not None
            or data.invalidated_at is not None
        ):
            raise InvalidPasswordReset()
        proof = self._proof(data.key_version, data.created_at).make_token(credentials)
        payload = {
            "challenge_id": str(data.challenge_id),
            "account_id": str(data.account_id),
            "email": data.email_snapshot,
            "purpose": "password_reset",
            "expires_at": data.expires_at.isoformat(),
            "key_version": data.key_version,
            "credential_proof": proof,
        }
        return data.key_version + ":" + self._signer(data.key_version).sign_object(payload)

    def verify(self, token: str) -> PasswordResetClaims:
        try:
            if type(token) is not str or not 1 <= len(token) <= 4096:
                raise ValueError
            version, signed = token.split(":", 1)
            payload = self._signer(version).unsign_object(signed)
            if (
                type(payload) is not dict
                or set(payload)
                != {
                    "challenge_id",
                    "account_id",
                    "email",
                    "purpose",
                    "expires_at",
                    "key_version",
                    "credential_proof",
                }
                or any(type(value) is not str for value in payload.values())
                or payload["purpose"] != "password_reset"
                or payload["key_version"] != version
                or not 1 <= len(payload["email"]) <= 254
                or not 1 <= len(payload["expires_at"]) <= 40
                or not 1 <= len(payload["credential_proof"]) <= 128
            ):
                raise ValueError
            return PasswordResetClaims(
                UUID(payload["challenge_id"]),
                UUID(payload["account_id"]),
                payload["expires_at"],
                version,
                payload["email"],
                payload["credential_proof"],
            )
        except (ValueError, TypeError, KeyError, UnicodeError, signing.BadSignature):
            raise InvalidPasswordReset() from None

    def matches_credentials(self, claims, credentials, *, now):
        if type(claims) is not PasswordResetClaims or type(credentials) is not ResetCredentials:
            raise TypeError("Se requieren referencias internas de restablecimiento.")
        return (
            claims.account_id == credentials.account_id
            and claims.email_snapshot == credentials.email
            and self._proof(claims.key_version, now).check_token(
                credentials, claims.credential_proof
            )
        )
