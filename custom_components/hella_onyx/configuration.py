"""Configuration of the ONYX integration."""

from onyx_client.configuration.configuration import (
    normalize_local_address as _normalize_local_address,
)


def normalize_local_address(value: object) -> str | None:
    """Return the validated local address stripped, or None if empty or unset.

    Delegates validation to onyx-client so cloud and local URL rules stay aligned.
    Raises InvalidConfigurationException on invalid input.

    value: the local address string or None"""
    return _normalize_local_address(value)


class Configuration:
    """Configuration for the ONYX integration."""

    def __init__(
        self,
        scan_interval: int,
        min_dim_duration: int,
        max_dim_duration: int,
        additional_delay: int,
        interpolation_frequency: int,
        closed_tolerance: int,
        moving_timeout: int,
        fingerprint: str,
        token: str,
        local_address: str | None,
    ) -> None:
        """Initialize the configuration.

        scan_interval: interval in minutes to resync the event stream
        min_dim_duration: minimum dim duration in milliseconds
        max_dim_duration: maximum dim duration in milliseconds
        additional_delay: additional animation delay in milliseconds
        interpolation_frequency: interpolation update interval in seconds
        closed_tolerance: shutter closed tolerance in percent
        moving_timeout: maximum expected moving duration in seconds
        fingerprint: the ONYX.CENTER fingerprint
        token: the ONYX API access token
        local_address: optional local address of the ONYX.CENTER"""
        self.scan_interval = scan_interval
        self.min_dim_duration = min_dim_duration
        self.max_dim_duration = max_dim_duration
        self.additional_delay = additional_delay
        self.interpolation_frequency = interpolation_frequency
        self.closed_tolerance = closed_tolerance
        self.moving_timeout = moving_timeout
        self.fingerprint = fingerprint
        self.token = token
        self.local_address = local_address

    @property
    def is_local(self) -> bool:
        """Return True if the local API is used, False for the cloud API."""
        return self.local_address is not None

    def __str__(self) -> str:
        """Return a string representation without the access token."""
        return (
            f"Configuration(scan_interval={self.scan_interval}, "
            f"min_dim_duration={self.min_dim_duration}, "
            f"max_dim_duration={self.max_dim_duration}, "
            f"additional_delay={self.additional_delay}, "
            f"interpolation_frequency={self.interpolation_frequency}, "
            f"closed_tolerance={self.closed_tolerance}, "
            f"moving_timeout={self.moving_timeout}, "
            f"fingerprint={self.fingerprint}, "
            f"local_address={self.local_address})"
        )

    __repr__ = __str__
