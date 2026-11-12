"""Coordinación de admisión; solo transmite referencias HMAC al propietario M01."""

from config.identity_limits import bucket_key
from modules.identity.commands.attempt_limits import charge_attempts
from modules.identity.contracts.attempt_limits import BucketCharge


def admit_source(*, flow, network, configuration):
    maximum, seconds, _, _, _ = configuration.rules[flow]
    return charge_attempts(
        charges=(
            BucketCharge(
                bucket_key(configuration=configuration, parts=("ip", network)),
                *configuration.global_ip,
            ),
            BucketCharge(
                bucket_key(configuration=configuration, parts=(flow, "ip", network)),
                maximum,
                seconds,
            ),
        )
    )


def admit_subject(*, flow, network, subject, configuration):
    _, _, maximum, seconds, kind = configuration.rules[flow]
    parts = (flow, kind, network, subject) if kind == "pair" else (flow, kind, subject)
    return charge_attempts(
        charges=(
            BucketCharge(bucket_key(configuration=configuration, parts=parts), maximum, seconds),
        )
    )
