"""The ONYX.CENTER integration."""

import logging

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import (
    CONF_ACCESS_TOKEN,
    CONF_FORCE_UPDATE,
    CONF_SCAN_INTERVAL,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceEntry
from onyx_client.exception.invalid_configuration import InvalidConfigurationException
from onyx_client.utils.sanitize import protect

from .api_connector import APIConnector
from .config_flow import OnyxFlowHandler
from .configuration import Configuration, normalize_local_address
from .const import (
    CONF_ADDITIONAL_DELAY,
    CONF_CLOSED_TOLERANCE,
    CONF_FINGERPRINT,
    CONF_INTERPOLATION_FREQUENCY,
    CONF_LOCAL_ADDRESS,
    CONF_MAX_DIM_DURATION,
    CONF_MIN_DIM_DURATION,
    CONF_MOVING_TIMEOUT,
    DEFAULT_ADDITIONAL_DELAY,
    DEFAULT_CLOSED_TOLERANCE,
    DEFAULT_INTERPOLATION_FREQUENCY,
    DEFAULT_MAX_DIM_DURATION,
    DEFAULT_MIN_DIM_DURATION,
    DEFAULT_MOVING_TIMEOUT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .models import OnyxData
from .sensors.onyx_center import center_device_info

_LOGGER = protect(logging.getLogger(__name__))

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.COVER,
    Platform.LIGHT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.UPDATE,
]

type OnyxConfigEntry = ConfigEntry[OnyxData]


async def async_setup_entry(hass: HomeAssistant, entry: OnyxConfigEntry) -> bool:
    """Set up ONYX from a config entry.

    hass: the Home Assistant instance
    entry: the config entry to set up"""
    fingerprint = entry.data[CONF_FINGERPRINT]
    token = entry.data[CONF_ACCESS_TOKEN]
    try:
        local_address = normalize_local_address(entry.options.get(CONF_LOCAL_ADDRESS))
    except InvalidConfigurationException as ex:
        raise ConfigEntryError(f"invalid local address: {ex}") from ex
    scan_interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    interpolation_frequency = entry.options.get(
        CONF_INTERPOLATION_FREQUENCY, DEFAULT_INTERPOLATION_FREQUENCY
    )
    additional_delay = entry.options.get(
        CONF_ADDITIONAL_DELAY, DEFAULT_ADDITIONAL_DELAY
    )
    closed_tolerance = entry.options.get(
        CONF_CLOSED_TOLERANCE, DEFAULT_CLOSED_TOLERANCE
    )
    moving_timeout = entry.options.get(CONF_MOVING_TIMEOUT, DEFAULT_MOVING_TIMEOUT)
    min_dim_duration = entry.options.get(
        CONF_MIN_DIM_DURATION, DEFAULT_MIN_DIM_DURATION
    )
    max_dim_duration = entry.options.get(
        CONF_MAX_DIM_DURATION, DEFAULT_MAX_DIM_DURATION
    )

    _LOGGER.debug("setting up %s integration", DOMAIN)

    onyx_config = Configuration(
        scan_interval,
        min_dim_duration,
        max_dim_duration,
        additional_delay,
        interpolation_frequency,
        closed_tolerance,
        moving_timeout,
        fingerprint,
        token,
        local_address,
    )
    # the fingerprint is deliberately logged: it is no credential, and the client
    # identifies the ONYX.CENTER by it in its own logs; the token is not part of
    # Configuration.__str__
    _LOGGER.info(
        "using the %s API: %s",
        "local" if onyx_config.is_local else "cloud",
        onyx_config,
    )
    onyx_api = APIConnector(hass, onyx_config, entry)
    await onyx_api.async_config_entry_first_refresh()

    center_info = center_device_info(
        onyx_api,
        onyx_api.update_status.current if onyx_api.update_status else None,
    )
    center_device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers=center_info.identifiers,
        name=center_info.name,
        manufacturer=center_info.manufacturer,
        model=center_info.model,
        sw_version=center_info.sw_version,
    )
    onyx_api.center_device_id = center_device.id

    entry.runtime_data = OnyxData(api=onyx_api)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: OnyxConfigEntry) -> bool:
    """Unload a config entry.

    hass: the Home Assistant instance
    entry: the config entry to unload"""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant,
    config_entry: OnyxConfigEntry,
    device_entry: DeviceEntry,
) -> bool:
    """Allow removing devices that are no longer reported by the ONYX.CENTER.

    hass: the Home Assistant instance
    config_entry: the config entry owning the device
    device_entry: the device registry entry to check"""
    if config_entry.state is not ConfigEntryState.LOADED:
        return False
    api = config_entry.runtime_data.api
    active_ids = set(api.devices) | {api.config.fingerprint}
    return not any(
        domain == DOMAIN and identifier in active_ids
        for domain, identifier in device_entry.identifiers
    )


async def async_migrate_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Migrate old config entries to the current version.

    hass: the Home Assistant instance
    config_entry: the config entry to migrate"""
    _LOGGER.debug(
        "migrating from version %d.%d", config_entry.version, config_entry.minor_version
    )

    if config_entry.version > OnyxFlowHandler.VERSION:
        _LOGGER.error(
            "cannot downgrade config entry from version %d.%d",
            config_entry.version,
            config_entry.minor_version,
        )
        return False

    if config_entry.version == 1:
        old_data = {**config_entry.data}

        new_data = {
            CONF_FINGERPRINT: old_data.get(CONF_FINGERPRINT),
            CONF_ACCESS_TOKEN: old_data.get(CONF_ACCESS_TOKEN),
        }
        new_options = {
            CONF_SCAN_INTERVAL: old_data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            CONF_MIN_DIM_DURATION: old_data.get(
                CONF_MIN_DIM_DURATION, DEFAULT_MIN_DIM_DURATION
            ),
            CONF_MAX_DIM_DURATION: old_data.get(
                CONF_MAX_DIM_DURATION, DEFAULT_MAX_DIM_DURATION
            ),
        }
        hass.config_entries.async_update_entry(
            config_entry, data=new_data, options=new_options, version=2, minor_version=1
        )

    if config_entry.version == 2:
        old_values = {**config_entry.data, **config_entry.options}

        new_data = {
            CONF_FINGERPRINT: config_entry.data.get(CONF_FINGERPRINT),
            CONF_ACCESS_TOKEN: config_entry.data.get(CONF_ACCESS_TOKEN),
        }
        new_options = {
            CONF_SCAN_INTERVAL: old_values.get(
                CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
            ),
            CONF_INTERPOLATION_FREQUENCY: old_values.get(
                CONF_INTERPOLATION_FREQUENCY, DEFAULT_INTERPOLATION_FREQUENCY
            ),
            CONF_MIN_DIM_DURATION: old_values.get(
                CONF_MIN_DIM_DURATION, DEFAULT_MIN_DIM_DURATION
            ),
            CONF_MAX_DIM_DURATION: old_values.get(
                CONF_MAX_DIM_DURATION, DEFAULT_MAX_DIM_DURATION
            ),
        }
        if old_values.get(CONF_LOCAL_ADDRESS):
            new_options[CONF_LOCAL_ADDRESS] = old_values[CONF_LOCAL_ADDRESS]
        hass.config_entries.async_update_entry(
            config_entry, data=new_data, options=new_options, version=3, minor_version=1
        )

    if config_entry.version == 3 and config_entry.minor_version < 2:
        new_options = {
            **config_entry.options,
            CONF_CLOSED_TOLERANCE: config_entry.options.get(
                CONF_CLOSED_TOLERANCE, DEFAULT_CLOSED_TOLERANCE
            ),
            CONF_MOVING_TIMEOUT: config_entry.options.get(
                CONF_MOVING_TIMEOUT, DEFAULT_MOVING_TIMEOUT
            ),
        }
        hass.config_entries.async_update_entry(
            config_entry, options=new_options, minor_version=2
        )

    if config_entry.version == 3 and config_entry.minor_version < 3:
        # force_update was removed with the event stream (API v6)
        new_options = {
            key: value
            for key, value in config_entry.options.items()
            if key != CONF_FORCE_UPDATE
        }
        hass.config_entries.async_update_entry(
            config_entry, options=new_options, minor_version=3
        )

    if config_entry.version == 3 and config_entry.minor_version < 4:
        update_kwargs: dict[str, object] = {"minor_version": 4}
        fingerprint = config_entry.data.get(CONF_FINGERPRINT)
        if config_entry.unique_id is None and fingerprint:
            existing_ids = {
                entry.unique_id
                for entry in hass.config_entries.async_entries(DOMAIN)
                if entry.entry_id != config_entry.entry_id
            }
            if fingerprint not in existing_ids:
                update_kwargs["unique_id"] = fingerprint
        hass.config_entries.async_update_entry(config_entry, **update_kwargs)

    _LOGGER.info(
        "migration to version %d.%d successful",
        config_entry.version,
        config_entry.minor_version,
    )

    return True
