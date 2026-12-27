"""Reglas técnicas iniciales, configurables en servidor y sin confianza en el cliente."""

import ipaddress
import json
from dataclasses import dataclass, field
from types import MappingProxyType

from django.conf import settings
from django.utils.crypto import salted_hmac

from modules.identity.contracts.attempt_limits import AttemptLimitsUnavailable, BucketCharge

# (máximo IP de operación, ventana IP, máximo sujeto/par, ventana sujeto, clase)
DEFAULT_RULES = MappingProxyType(
    {
        "register": (240, 3600, 3, 3600, "pair"),
        "login": (120, 600, 10, 600, "pair"),
        "confirmation_request": (120, 600, 3, 300, "account"),
        "confirmation_consume": (120, 600, 5, 600, "token"),
        "reset_request": (120, 600, 5, 900, "email"),
        "reset_consume": (120, 600, 5, 600, "token"),
        "recovery_request": (30, 3600, 3, 3600, "email"),
        "recovery_decision": (60, 600, 30, 600, "account"),
        # Escrituras de negocio por cuenta y lectura de contactos de la bolsa.
        "business_write": (600, 600, 60, 600, "account"),
        "directory_detail": (600, 600, 120, 600, "account"),
    }
)


@dataclass(frozen=True, slots=True)
class LimitConfiguration:
    secret: str = field(repr=False)
    global_ip: tuple[int, int]
    rules: dict
    trusted_proxies: tuple


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def limit_configuration():
    try:
        secret = settings.IDENTITY_LIMITS_SECRET
        if type(secret) is not str or len(secret) < 32:
            raise ValueError
        raw = settings.IDENTITY_LIMITS_OVERRIDES
        if type(raw) is not str or len(raw) > 8192:
            raise ValueError
        overrides = json.loads(raw, object_pairs_hook=_object)
        if type(overrides) is not dict or set(overrides) - (set(DEFAULT_RULES) | {"global_ip"}):
            raise ValueError
        rules = dict(DEFAULT_RULES)
        global_ip = (600, 600)
        for key, values in overrides.items():
            size = 2 if key == "global_ip" else 4
            if type(values) is not list or len(values) != size:
                raise ValueError
            for index in range(0, size, 2):
                BucketCharge("0" * 64, values[index], values[index + 1])
            if key == "global_ip":
                global_ip = tuple(values)
            else:
                rules[key] = (*values, rules[key][4])
        proxies = settings.IDENTITY_TRUSTED_PROXY_NETWORKS
        if (
            type(proxies) is not list
            or len(proxies) > 64
            or any(type(value) is not str for value in proxies)
        ):
            raise ValueError
        networks = tuple(ipaddress.ip_network(value, strict=True) for value in proxies)
        if any(network.prefixlen == 0 for network in networks):
            raise ValueError
        return LimitConfiguration(
            secret,
            global_ip,
            rules,
            networks,
        )
    except (ValueError, TypeError, AttributeError, RecursionError):
        raise AttemptLimitsUnavailable() from None


def _address(value):
    if type(value) is not str or not value or len(value) > 64 or "%" in value:
        raise ValueError
    address = ipaddress.ip_address(value)
    return (
        address.ipv4_mapped
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped
        else address
    )


def client_network(*, remote_addr, forwarded_for, configuration):
    try:
        peer = _address(remote_addr)

        def trusted(addr):
            return any(addr in network for network in configuration.trusted_proxies)

        if trusted(peer) and forwarded_for:
            if type(forwarded_for) is not str or len(forwarded_for) > 2048:
                raise ValueError
            hops = forwarded_for.split(",")
            if len(hops) > 10:
                raise ValueError
            for value in reversed(hops):
                if not trusted(peer):
                    break
                peer = _address(value.strip())
        # Las direcciones temporales IPv6 de un /64 comparten el mismo presupuesto.
        return (
            str(ipaddress.ip_network((peer, 64), strict=False)) if peer.version == 6 else str(peer)
        )
    except (ValueError, TypeError):
        raise AttemptLimitsUnavailable() from None


def bucket_key(*, configuration, parts):
    payload = json.dumps(parts, ensure_ascii=True, separators=(",", ":"))
    return salted_hmac(
        "entrepares.identity.attempts.v1", payload, secret=configuration.secret, algorithm="sha256"
    ).hexdigest()
