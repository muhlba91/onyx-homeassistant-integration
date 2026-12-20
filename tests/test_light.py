"""Test for the ONYX Light Entity."""

from unittest.mock import MagicMock, patch

from homeassistant.config_entries import ConfigEntry
from onyx_client.data.device_mode import DeviceMode
from onyx_client.device.light import Light
from onyx_client.device.shutter import Shutter
from onyx_client.enum.device_type import DeviceType

from custom_components.hella_onyx import DOMAIN
from custom_components.hella_onyx.light import async_setup_entry
from custom_components.hella_onyx.models import OnyxData


@patch("homeassistant.core.HomeAssistant")
async def test_async_setup_entry(mock_hass):
    config_entry = ConfigEntry(
        version=1,
        minor_version=1,
        domain=DOMAIN,
        title="entry",
        data={},
        source="source",
        unique_id="onyx",
        options={},
        discovery_keys={},
        subentries_data={},
    )
    api = MagicMock()
    api.devices = {
        "shutter": Shutter(
            "shutter",
            "name",
            DeviceType.RAFFSTORE_90,
            DeviceMode(DeviceType.RAFFSTORE_90),
            [],
        ),
        "light": Light(
            "light",
            "name",
            DeviceType.BASIC_LIGHT,
            DeviceMode(DeviceType.BASIC_LIGHT),
            [],
        ),
        "none": Shutter(
            "none",
            "name",
            DeviceType.UNKNOWN,
            DeviceMode(DeviceType.UNKNOWN),
            [],
        ),
    }
    config_entry.runtime_data = OnyxData(api=api)
    add_entities = MagicMock()

    await async_setup_entry(mock_hass, config_entry, add_entities)
    add_entities.assert_called_once()
    entities = add_entities.call_args.args[0]
    assert len(entities) == 1
    entity = entities[0]
    assert entity._uuid == "light"
    assert entity._name == "name"
    assert entity._type == DeviceType.BASIC_LIGHT
    assert entity.api == api


@patch("homeassistant.core.HomeAssistant")
async def test_async_setup_entry_filter_all(mock_hass):
    config_entry = ConfigEntry(
        version=1,
        minor_version=1,
        domain=DOMAIN,
        title="entry",
        data={},
        source="source",
        unique_id="onyx",
        options={},
        discovery_keys={},
        subentries_data={},
    )
    api = MagicMock()
    api.devices = {
        "shutter": Shutter(
            "shutter",
            "name",
            DeviceType.RAFFSTORE_90,
            DeviceMode(DeviceType.RAFFSTORE_90),
            [],
        )
    }
    config_entry.runtime_data = OnyxData(api=api)
    add_entities = MagicMock()

    await async_setup_entry(mock_hass, config_entry, add_entities)
    add_entities.assert_called_once_with([])
