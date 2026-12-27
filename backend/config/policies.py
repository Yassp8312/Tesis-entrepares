"""Reúne la configuración aprobada en el servidor en una política inmutable por petición."""

from django.conf import settings

from application.policy import OperationalPolicy
from config.access_state import access_projection_policy
from core.problems import Problem
from modules.access.contracts.projection import AccessStateUnavailable

KINDS = {"university", "private", "state_other", "other"}


def operational_policy():
    try:
        access = access_projection_policy()
        kinds = frozenset(settings.ORGANIZATION_ONBOARDING_KINDS)
        currencies = frozenset(settings.FUNDING_CURRENCIES)
        if kinds - KINDS or any(len(c) != 3 or not c.isupper() for c in currencies):
            raise ValueError
    except (AccessStateUnavailable, ValueError, TypeError):
        raise Problem("POLICY_NOT_CONFIGURED") from None
    return OperationalPolicy(access=access, onboarding_kinds=kinds, currencies=currencies)
