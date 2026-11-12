"""Raíces y condiciones orientativas proceden del servidor; vacías por defecto."""

import json
import re
from uuid import UUID

from django.conf import settings

from config.recovery import recovery_protocol
from modules.access.contracts import Condition
from modules.access.contracts.projection import AccessProjectionPolicy, AccessStateUnavailable
from modules.identity.contracts.recovery import RecoveryFailure


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def access_projection_policy():
    try:
        roots = settings.ACCESS_TRUSTED_ROOT_IDS
        if type(roots) is not list or any(type(value) is not str for value in roots):
            raise ValueError
        roots = frozenset(UUID(value) for value in roots)
        raw = settings.ACCESS_POLICY_REFERENCES
        if type(raw) is not str or len(raw) > 16384:
            raise ValueError
        references = json.loads(raw, object_pairs_hook=_object)
        if type(references) is not dict:
            raise ValueError
        conditions = set()
        for key, value in references.items():
            condition = Condition(key)
            if (
                condition is Condition.RECOVERY_PROTOCOL
                or type(value) is not str
                or not value.strip()
                or len(value) > 1000
            ):
                raise ValueError
            conditions.add(condition)
        audit_types = settings.ACCESS_ALLOWED_AUDIT_TYPES
        if (
            type(audit_types) is not list
            or len(audit_types) > 100
            or any(
                type(value) is not str
                or re.fullmatch(r"[A-Za-z][A-Za-z0-9_.:-]{0,79}", value) is None
                for value in audit_types
            )
        ):
            raise ValueError
    except (ValueError, TypeError, AttributeError, RecursionError):
        raise AccessStateUnavailable() from None
    recovery_roots = frozenset()
    try:
        recovery = recovery_protocol()
        if recovery.reference:
            recovery_roots = recovery.trusted_root_ids
            conditions.add(Condition.RECOVERY_PROTOCOL)
    except RecoveryFailure:
        # Una configuración inválida de esa operación no retira los derechos
        # propios o representaciones ajenos a la recuperación.
        pass
    return AccessProjectionPolicy(
        roots, recovery_roots, frozenset(conditions), frozenset(audit_types)
    )
