"""Habilitación explícita del procedimiento; ninguna raíz se infiere de is_staff."""

from uuid import UUID

from django.conf import settings

from modules.identity.contracts.recovery import RecoveryFailure, RecoveryProtocol


def recovery_protocol():
    try:
        roots = settings.RECOVERY_TRUSTED_ROOT_IDS
        if type(roots) is not list or any(type(item) is not str for item in roots):
            raise ValueError
        return RecoveryProtocol(
            settings.RECOVERY_PROCEDURE,
            frozenset(UUID(item) for item in roots),
        )
    except (ValueError, TypeError, AttributeError):
        raise RecoveryFailure("POLICY_NOT_CONFIGURED") from None
