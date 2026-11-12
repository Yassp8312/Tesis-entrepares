"""HMAC, configuración acotada y extracción de origen sin confianza en cabeceras ajenas."""

import pytest

from config.identity_limits import bucket_key, client_network, limit_configuration
from modules.identity.contracts.attempt_limits import AttemptLimitsUnavailable, BucketCharge

SECRET = "synthetic-attempt-limits-secret-" + "x" * 40


@pytest.fixture
def configuration(settings):
    settings.IDENTITY_LIMITS_SECRET = SECRET
    settings.IDENTITY_LIMITS_OVERRIDES = "{}"
    settings.IDENTITY_TRUSTED_PROXY_NETWORKS = []
    return limit_configuration()


def test_hmac_is_stable_purpose_bound_and_contains_no_subject_or_secret(configuration):
    value = "private-synthetic@example.invalid"
    first = bucket_key(configuration=configuration, parts=("login", "pair", "192.0.2.3", value))
    assert len(first) == 64 and int(first, 16)
    assert first == bucket_key(
        configuration=configuration, parts=("login", "pair", "192.0.2.3", value)
    )
    assert first != bucket_key(
        configuration=configuration, parts=("reset_request", "pair", "192.0.2.3", value)
    )
    assert value not in first and SECRET not in repr(configuration)


@pytest.mark.parametrize(
    "header", ["198.51.100.9", "bad header", "10.0.0.1, 198.51.100.9", "x" * 3000]
)
def test_untrusted_peer_cannot_choose_a_forwarded_identity(configuration, header):
    assert (
        client_network(remote_addr="192.0.2.1", forwarded_for=header, configuration=configuration)
        == "192.0.2.1"
    )


@pytest.mark.parametrize(
    "peer,expected",
    [
        ("::ffff:192.0.2.1", "192.0.2.1"),
        ("2001:db8:1:2::3", "2001:db8:1:2::/64"),
        ("2001:db8:1:2::abc", "2001:db8:1:2::/64"),
    ],
)
def test_network_canonicalization_is_conservative(configuration, peer, expected):
    assert (
        client_network(remote_addr=peer, forwarded_for=None, configuration=configuration)
        == expected
    )


def test_trusted_chain_uses_rightmost_untrusted_hop(configuration, settings):
    settings.IDENTITY_TRUSTED_PROXY_NETWORKS = ["10.0.0.0/8"]
    config = limit_configuration()
    assert (
        client_network(
            remote_addr="10.0.0.1",
            forwarded_for="192.0.2.250, 198.51.100.9, 10.0.0.2",
            configuration=config,
        )
        == "198.51.100.9"
    )


@pytest.mark.parametrize("value", [None, "", "unknown", "fe80::1%eth0", "127.0.0.1:80"])
def test_missing_or_ambiguous_peer_fails_closed(configuration, value):
    with pytest.raises(AttemptLimitsUnavailable):
        client_network(remote_addr=value, forwarded_for=None, configuration=configuration)


@pytest.mark.parametrize(
    "field,value",
    [
        ("IDENTITY_LIMITS_SECRET", "short"),
        ("IDENTITY_LIMITS_OVERRIDES", "[]"),
        ("IDENTITY_LIMITS_OVERRIDES", '{"unknown":[1,60,1,60]}'),
        ("IDENTITY_LIMITS_OVERRIDES", '{"login":[0,60,1,60]}'),
        ("IDENTITY_LIMITS_OVERRIDES", '{"login":[true,60,1,60]}'),
        ("IDENTITY_LIMITS_OVERRIDES", '{"login":[1,86401,1,60]}'),
        ("IDENTITY_LIMITS_OVERRIDES", '{"login":[1,60]}'),
        ("IDENTITY_LIMITS_OVERRIDES", '{"global_ip":[1,60],"global_ip":[2,60]}'),
        ("IDENTITY_TRUSTED_PROXY_NETWORKS", ["0.0.0.0/0"]),
        ("IDENTITY_TRUSTED_PROXY_NETWORKS", ["::/0"]),
        ("IDENTITY_TRUSTED_PROXY_NETWORKS", ["not-a-network"]),
    ],
)
def test_configuration_cannot_disable_or_ambiguously_replace_limits(
    configuration, settings, field, value
):
    setattr(settings, field, value)
    with pytest.raises(AttemptLimitsUnavailable):
        limit_configuration()


@pytest.mark.parametrize(
    "key,maximum,seconds",
    [
        ("email@example.invalid", 1, 60),
        ("a" * 64, True, 60),
        ("a" * 64, 0, 60),
        ("a" * 64, 1, 0),
        ("a" * 64, 1, 86401),
    ],
)
def test_owner_contract_rejects_plain_subjects_and_unbounded_values(key, maximum, seconds):
    with pytest.raises(ValueError):
        BucketCharge(key, maximum, seconds)
