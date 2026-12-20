"""Test for the ONYX Configuration."""

import pytest
from onyx_client.exception.invalid_configuration import InvalidConfigurationException

from custom_components.hella_onyx.configuration import (
    Configuration,
    normalize_local_address,
)


class TestConfiguration:
    def test_str(self):
        config = Configuration(1, 2, 3, 4, 5, 6, 7, "finger", "token", None)
        assert (
            str(config)
            == "Configuration(scan_interval=1, min_dim_duration=2, max_dim_duration=3, additional_delay=4, interpolation_frequency=5, closed_tolerance=6, moving_timeout=7, fingerprint=finger, local_address=None)"
        )

    def test_str_local_address(self):
        config = Configuration(1, 2, 3, 4, 5, 6, 7, "finger", "token", "192.168.1.1")
        assert (
            str(config)
            == "Configuration(scan_interval=1, min_dim_duration=2, max_dim_duration=3, additional_delay=4, interpolation_frequency=5, closed_tolerance=6, moving_timeout=7, fingerprint=finger, local_address=192.168.1.1)"
        )

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (None, None),
            ("", None),
            ("  ", None),
            ("10.0.0.1", "10.0.0.1"),
            (" 10.0.0.1 ", "10.0.0.1"),
            ("10.0.0.1:8443", "10.0.0.1:8443"),
            ("onyx.local", "onyx.local"),
            ("onyx.local:8443", "onyx.local:8443"),
            ("[::1]", "[::1]"),
            ("[::1]:8443", "[::1]:8443"),
        ],
    )
    def test_normalize_local_address(self, value, expected):
        assert normalize_local_address(value) == expected

    @pytest.mark.parametrize(
        "value",
        [
            5,
            "https://10.0.0.1",
            "10.0.0.1/api",
            "user@10.0.0.1",
            "10.0.0.1?x=1",
            "10.0.0.1#frag",
            "10.0.0.1:0",
            "bad host",
        ],
    )
    def test_normalize_local_address_rejects_invalid(self, value):
        with pytest.raises(InvalidConfigurationException):
            normalize_local_address(value)

    def test_is_local(self):
        assert not Configuration(1, 2, 3, 4, 5, 6, 7, "f", "t", None).is_local
        assert Configuration(1, 2, 3, 4, 5, 6, 7, "f", "t", "10.0.0.1").is_local
