"""Test for the ONYX Sensors."""

from unittest.mock import MagicMock, patch

from homeassistant.config_entries import ConfigEntry
from onyx_client.data.device_mode import DeviceMode
from onyx_client.data.enum_value import EnumValue
from onyx_client.data.numeric_value import NumericValue
from onyx_client.device.device import Device
from onyx_client.device.input import Input
from onyx_client.device.light import Light
from onyx_client.device.shutter import Shutter
from onyx_client.device.tag_sun import TagSun
from onyx_client.device.tag_temperature import TagTemperature
from onyx_client.device.weather import Weather
from onyx_client.enum.device_type import DeviceType

from custom_components.hella_onyx import DOMAIN
from custom_components.hella_onyx.models import OnyxData
from custom_components.hella_onyx.sensor import async_setup_entry
from custom_components.hella_onyx.sensors.device_type import (
    OnyxSensorUnknownDeviceType,
)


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
        "weather": Weather(
            "weather",
            "name",
            DeviceType.WEATHER,
            DeviceMode(DeviceType.WEATHER),
            [],
            temperature=NumericValue(
                value=1,
                minimum=0,
                maximum=1,
                readonly=False,
            ),
            humidity=NumericValue(
                value=1,
                minimum=0,
                maximum=1,
                readonly=False,
            ),
            air_pressure=NumericValue(
                value=1,
                minimum=0,
                maximum=1,
                readonly=False,
            ),
            wind_peak=NumericValue(
                value=1,
                minimum=0,
                maximum=1,
                readonly=False,
            ),
            sun_brightness_peak=NumericValue(
                value=1,
                minimum=0,
                maximum=1,
                readonly=False,
            ),
            sun_brightness_sink=NumericValue(
                value=1,
                minimum=0,
                maximum=1,
                readonly=False,
            ),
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
    assert [entry.unique_id for entry in entities] == [
        "shutter/DeviceType",
        "shutter/ActiveCommand",
        "light/DeviceType",
        "light/ActiveCommand",
        "weather/DeviceType",
        "weather/Temperature",
        "weather/Humidity",
        "weather/AirPressure",
        "weather/WindPeak",
        "weather/SunBrightnessPeak",
        "weather/SunBrightnessSink",
        "none/DeviceType",
    ]
    assert isinstance(entities[-1], OnyxSensorUnknownDeviceType)
    for entry in entities:
        assert entry.api == api
        assert entry._type is not None
        assert entry._name == "name"


@patch("homeassistant.core.HomeAssistant")
async def test_async_setup_entry_v6_devices(mock_hass):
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
        "pergola": Shutter(
            "pergola",
            "name",
            DeviceType.PERGOLA_SLAT_ROOF,
            DeviceMode(DeviceType.PERGOLA_SLAT_ROOF),
            [],
            system_state=EnumValue("ok", ["ok", "collision"], True),
            temperature=NumericValue(214, -400, 1500, True),
            humidity=NumericValue(53, 0, 100, True),
        ),
        "weather": Weather(
            "weather",
            "name",
            DeviceType.WEATHER,
            DeviceMode(DeviceType.WEATHER),
            [],
            wind_speed=NumericValue(1500, 0, 100000, True),
        ),
        "input": Input(
            "input",
            "name",
            DeviceType.INPUT,
            DeviceMode(DeviceType.INPUT),
            [],
            input_type=EnumValue("rain_sensor", [], True),
            input_active=EnumValue("false", ["true", "false"], True),
        ),
    }
    config_entry.runtime_data = OnyxData(api=api)
    add_entities = MagicMock()

    await async_setup_entry(mock_hass, config_entry, add_entities)
    entities = add_entities.call_args.args[0]
    assert [entry.unique_id for entry in entities] == [
        "pergola/DeviceType",
        "pergola/Temperature",
        "pergola/Humidity",
        "pergola/SystemState",
        "pergola/ActiveCommand",
        "weather/DeviceType",
        "weather/WindSpeed",
        "input/DeviceType",
    ]


@patch("homeassistant.core.HomeAssistant")
async def test_async_setup_entry_with_no_humidity_and_pressure(mock_hass):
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

    weather = Weather(
        "weather",
        "name",
        DeviceType.WEATHER,
        DeviceMode(DeviceType.WEATHER),
        [],
        temperature=NumericValue(
            value=1,
            minimum=0,
            maximum=1,
            readonly=False,
        ),
        wind_peak=NumericValue(
            value=1,
            minimum=0,
            maximum=1,
            readonly=False,
        ),
        sun_brightness_peak=NumericValue(
            value=1,
            minimum=0,
            maximum=1,
            readonly=False,
        ),
        sun_brightness_sink=NumericValue(
            value=1,
            minimum=0,
            maximum=1,
            readonly=False,
        ),
    )
    api = MagicMock()
    api.devices = {
        "weather": weather,
    }
    config_entry.runtime_data = OnyxData(api=api)
    add_entities = MagicMock()

    await async_setup_entry(mock_hass, config_entry, add_entities)
    add_entities.assert_called_once()
    entities = add_entities.call_args.args[0]
    assert [entry.unique_id for entry in entities] == [
        "weather/DeviceType",
        "weather/Temperature",
        "weather/WindPeak",
        "weather/SunBrightnessPeak",
        "weather/SunBrightnessSink",
    ]


@patch("homeassistant.core.HomeAssistant")
async def test_async_setup_entry_tags(mock_hass):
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
        "sun": TagSun(
            "sun",
            "name",
            DeviceType.TAG_SUN,
            DeviceMode(DeviceType.TAG_SUN),
            [],
            NumericValue(1000, 0, 150000, True),
            NumericValue(2000, 0, 150000, True),
            NumericValue(500, 0, 150000, True),
        ),
        "temperature": TagTemperature(
            "temperature",
            "name",
            DeviceType.TAG_TEMPERATURE,
            DeviceMode(DeviceType.TAG_TEMPERATURE),
            [],
            NumericValue(214, -400, 1000, True),
            NumericValue(53, 0, 100, True),
        ),
    }
    config_entry.runtime_data = OnyxData(api=api)
    add_entities = MagicMock()

    await async_setup_entry(mock_hass, config_entry, add_entities)
    entities = add_entities.call_args.args[0]
    assert [entry.unique_id for entry in entities] == [
        "sun/DeviceType",
        "sun/SunBrightnessPeak",
        "sun/SunBrightnessSink",
        "sun/SunBrightness",
        "temperature/DeviceType",
        "temperature/Temperature",
        "temperature/Humidity",
    ]
    for entry in entities:
        assert entry.api == api
        assert entry._type is not None
        assert entry._name == "name"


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
        "click": Device(
            "click",
            "name",
            DeviceType.CLICK,
            DeviceMode(DeviceType.CLICK),
            [],
        ),
        # unsupported type that exposes weather-like attributes: must be filtered
        "unknown": MagicMock(device_type=DeviceType.CLICK),
    }
    config_entry.runtime_data = OnyxData(api=api)
    add_entities = MagicMock()

    await async_setup_entry(mock_hass, config_entry, add_entities)
    add_entities.assert_called_once_with([])
