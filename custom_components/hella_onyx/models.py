"""Models for the ONYX integration."""

from dataclasses import dataclass

from .api_connector import APIConnector


@dataclass
class OnyxData:
    """Runtime data for the ONYX integration."""

    api: APIConnector
