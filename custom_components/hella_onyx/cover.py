"""The ONYX shutter entity."""

import logging
from collections.abc import Callable

from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import DiscoveryInfoType

from . import OnyxConfigEntry
from .sensors.shutter import OnyxShutter

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OnyxConfigEntry,
    async_add_entities: Callable,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up the ONYX shutter platform.

    hass: the Home Assistant instance
    entry: the config entry being set up
    async_add_entities: callback to register entities
    discovery_info: optional discovery metadata"""
    api = entry.runtime_data.api

    shutters = [
        OnyxShutter(api, device.name, device.device_type, device_id)
        for device_id, device in filter(
            lambda item: item[1].device_type.is_shutter(),
            api.devices.items(),
        )
    ]
    _LOGGER.info("adding %s hella_onyx shutter entities", len(shutters))
    async_add_entities(shutters)
