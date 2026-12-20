"""Test for ONYX integration init, setup and teardown."""

import logging
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import (
    CONF_ACCESS_TOKEN,
    CONF_FORCE_UPDATE,
    CONF_SCAN_INTERVAL,
)
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant.common import MockConfigEntry

from custom_components.hella_onyx import (
    DOMAIN,
    PLATFORMS,
    async_migrate_entry,
    async_remove_config_entry_device,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.hella_onyx.const import (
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
)
from custom_components.hella_onyx.models import OnyxData

from .helpers import FakeClient, shutter, snapshot


def _mock_hass():
    hass = MagicMock()
    registry = MagicMock()
    registry.async_get_or_create.return_value = MagicMock(id="center_device_id")
    hass.data = {dr.DATA_REGISTRY: registry}
    hass.config_entries.async_forward_entry_setups = AsyncMock(return_value=True)
    hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    return hass


@pytest.fixture
def mock_config_entry():
    return ConfigEntry(
        version=3,
        minor_version=4,
        domain=DOMAIN,
        title="test_fingerprint",
        data={
            CONF_FINGERPRINT: "fingerprint_123",
            CONF_ACCESS_TOKEN: "token_123",
        },
        source="user",
        unique_id="fingerprint_123",
        options={
            CONF_LOCAL_ADDRESS: "192.168.1.50",
            CONF_SCAN_INTERVAL: 120,
            CONF_INTERPOLATION_FREQUENCY: 5,
            CONF_ADDITIONAL_DELAY: 1000,
            CONF_CLOSED_TOLERANCE: 4,
            CONF_MOVING_TIMEOUT: 240,
            CONF_MIN_DIM_DURATION: 200,
            CONF_MAX_DIM_DURATION: 2000,
        },
        discovery_keys={},
        subentries_data={},
    )


@pytest.mark.parametrize(
    ("option", "expected", "api"),
    [
        (None, None, "cloud"),
        ("", None, "cloud"),
        ("  ", None, "cloud"),
        (" 192.168.1.50 ", "192.168.1.50", "local"),
    ],
)
@patch("custom_components.hella_onyx.APIConnector")
async def test_async_setup_entry_local_address(
    mock_api_connector_class, mock_config_entry, option, expected, api, caplog
):
    caplog.set_level(logging.INFO)
    hass = _mock_hass()
    mock_api = MagicMock()
    mock_api.async_config_entry_first_refresh = AsyncMock()
    mock_api.update_status = None
    mock_api_connector_class.return_value = mock_api
    entry = MagicMock()
    entry.entry_id = "entry_id"
    entry.data = mock_config_entry.data
    entry.options = {**mock_config_entry.options, CONF_LOCAL_ADDRESS: option}

    assert await async_setup_entry(hass, entry)
    config = mock_api_connector_class.call_args.args[1]
    assert config.local_address == expected
    assert config.is_local is (expected is not None)
    assert mock_api.center_device_id == "center_device_id"
    assert f"using the {api} API" in caplog.text
    assert "token_123" not in caplog.text


async def test_async_setup_entry_invalid_local_address(mock_config_entry):
    hass = MagicMock()
    entry = MagicMock()
    entry.data = mock_config_entry.data
    entry.options = {CONF_LOCAL_ADDRESS: "https://192.168.1.50"}

    with pytest.raises(ConfigEntryError):
        await async_setup_entry(hass, entry)


@patch("custom_components.hella_onyx.APIConnector")
async def test_async_setup_entry_and_unload(
    mock_api_connector_class, mock_config_entry
):
    hass = _mock_hass()
    mock_api = MagicMock()
    mock_api.async_config_entry_first_refresh = AsyncMock()
    mock_api.update_status = None
    mock_api_connector_class.return_value = mock_api

    task_mock = MagicMock()
    hass.async_create_background_task.return_value = task_mock

    result = await async_setup_entry(hass, mock_config_entry)
    assert result is True
    mock_api_connector_class.assert_called_once()
    call_args, _call_kwargs = mock_api_connector_class.call_args
    assert call_args[0] == hass
    config = call_args[1]
    assert config.fingerprint == "fingerprint_123"
    assert config.token == "token_123"
    assert config.local_address == "192.168.1.50"
    assert config.scan_interval == 120
    assert config.interpolation_frequency == 5
    assert config.additional_delay == 1000
    assert config.closed_tolerance == 4
    assert config.moving_timeout == 240
    assert config.min_dim_duration == 200
    assert config.max_dim_duration == 2000
    assert call_args[2] == mock_config_entry
    assert isinstance(mock_config_entry.runtime_data, OnyxData)
    assert mock_config_entry.runtime_data.api == mock_api

    unload_result = await async_unload_entry(hass, mock_config_entry)
    assert unload_result is True
    hass.config_entries.async_unload_platforms.assert_called_once_with(
        mock_config_entry, PLATFORMS
    )


async def test_first_setup_links_devices_to_hub_without_deprecation_warnings(
    hass, caplog
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=3,
        minor_version=4,
        unique_id="fingerprint_123",
        title="fingerprint_123",
        data={
            CONF_FINGERPRINT: "fingerprint_123",
            CONF_ACCESS_TOKEN: "token_123",
        },
        options={},
    )
    entry.add_to_hass(hass)
    client = FakeClient([snapshot(shutter("shutter_1"))])

    with (
        caplog.at_level(logging.WARNING),
        patch("custom_components.hella_onyx.api_connector.create", return_value=client),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    registry = dr.async_get(hass)
    center = registry.async_get_device_by_identifier(
        (DOMAIN, "fingerprint_123"), entry.entry_id
    )
    child = registry.async_get_device_by_identifier(
        (DOMAIN, "shutter_1"), entry.entry_id
    )
    assert center is not None
    assert center.name == "ONYX.CENTER"
    assert center.manufacturer == "Hella"
    assert center.model == "ONYX.CENTER"
    assert center.sw_version == "2.13.4"
    assert child is not None
    assert child.via_device_id == center.id

    warnings = [
        record.getMessage()
        for record in caplog.records
        if record.levelno >= logging.WARNING and record.name != "homeassistant.loader"
    ]
    assert warnings == []

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_async_remove_config_entry_device(mock_config_entry):
    hass = MagicMock()
    api = MagicMock()
    api.devices = {"dev1": MagicMock()}
    api.config.fingerprint = "fingerprint_123"
    object.__setattr__(mock_config_entry, "state", ConfigEntryState.LOADED)
    mock_config_entry.runtime_data = OnyxData(api=api)

    stale_device = MagicMock(identifiers={(DOMAIN, "removed")})
    active_device = MagicMock(identifiers={(DOMAIN, "dev1")})
    hub_device = MagicMock(identifiers={(DOMAIN, "fingerprint_123")})
    other_domain = MagicMock(identifiers={("other", "dev1")})

    assert await async_remove_config_entry_device(hass, mock_config_entry, stale_device)
    assert not await async_remove_config_entry_device(
        hass, mock_config_entry, active_device
    )
    assert not await async_remove_config_entry_device(
        hass, mock_config_entry, hub_device
    )
    assert await async_remove_config_entry_device(hass, mock_config_entry, other_domain)


async def test_async_remove_config_entry_device_unloaded(mock_config_entry):
    hass = MagicMock()
    object.__setattr__(mock_config_entry, "state", ConfigEntryState.NOT_LOADED)
    stale_device = MagicMock(identifiers={(DOMAIN, "removed")})
    assert not await async_remove_config_entry_device(
        hass, mock_config_entry, stale_device
    )


@patch("custom_components.hella_onyx.APIConnector")
async def test_async_setup_entry_options_fallbacks(mock_api_connector_class):
    hass = _mock_hass()
    mock_api = MagicMock()
    mock_api.async_config_entry_first_refresh = AsyncMock()
    mock_api.update_status = None
    mock_api_connector_class.return_value = mock_api
    hass.async_create_background_task.return_value = MagicMock()

    entry = ConfigEntry(
        version=3,
        minor_version=4,
        domain=DOMAIN,
        title="test_fingerprint",
        data={
            CONF_FINGERPRINT: "fp",
            CONF_ACCESS_TOKEN: "tok",
        },
        source="user",
        unique_id="fp",
        options={},
        discovery_keys={},
        subentries_data={},
    )

    await async_setup_entry(hass, entry)

    config = mock_api_connector_class.call_args[0][1]
    assert config.local_address is None
    assert config.scan_interval == DEFAULT_SCAN_INTERVAL
    assert config.interpolation_frequency == DEFAULT_INTERPOLATION_FREQUENCY
    assert config.additional_delay == DEFAULT_ADDITIONAL_DELAY
    assert config.closed_tolerance == DEFAULT_CLOSED_TOLERANCE
    assert config.moving_timeout == DEFAULT_MOVING_TIMEOUT
    assert config.min_dim_duration == DEFAULT_MIN_DIM_DURATION
    assert config.max_dim_duration == DEFAULT_MAX_DIM_DURATION
    hass.config_entries.async_forward_entry_setups.assert_called_once_with(
        entry, PLATFORMS
    )


@patch("custom_components.hella_onyx.APIConnector")
async def test_async_setup_entry_custom_option_keys(mock_api_connector_class):
    hass = _mock_hass()
    mock_api = MagicMock()
    mock_api.async_config_entry_first_refresh = AsyncMock()
    mock_api.update_status = None
    mock_api_connector_class.return_value = mock_api
    hass.async_create_background_task.return_value = MagicMock()

    entry = ConfigEntry(
        version=3,
        minor_version=4,
        domain=DOMAIN,
        title="test_fingerprint",
        data={
            CONF_FINGERPRINT: "fp",
            CONF_ACCESS_TOKEN: "tok",
        },
        source="user",
        unique_id="fp",
        options={
            CONF_SCAN_INTERVAL: 120,
            CONF_INTERPOLATION_FREQUENCY: 99,
            CONF_ADDITIONAL_DELAY: 888,
            CONF_CLOSED_TOLERANCE: 9,
            CONF_MOVING_TIMEOUT: 55,
            CONF_MIN_DIM_DURATION: 77,
            CONF_MAX_DIM_DURATION: 666,
        },
        discovery_keys={},
        subentries_data={},
    )

    await async_setup_entry(hass, entry)

    config = mock_api_connector_class.call_args[0][1]
    assert config.scan_interval == 120
    assert config.interpolation_frequency == 99
    assert config.additional_delay == 888
    assert config.closed_tolerance == 9
    assert config.moving_timeout == 55
    assert config.min_dim_duration == 77
    assert config.max_dim_duration == 666


def _v3_entry(minor_version, options, unique_id="test"):
    return ConfigEntry(
        version=3,
        minor_version=minor_version,
        domain=DOMAIN,
        title="test",
        data={CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "tok"},
        source="user",
        unique_id=unique_id,
        options=options,
        discovery_keys={},
        subentries_data={},
    )


def _migrating_hass(existing_entries=()):
    hass = MagicMock()

    def update(entry, **kwargs):
        for key, value in kwargs.items():
            object.__setattr__(entry, key, value)

    hass.config_entries.async_update_entry.side_effect = update
    hass.config_entries.async_entries.return_value = list(existing_entries)
    return hass


async def test_async_migrate_entry_rejects_downgrade():
    hass = _migrating_hass()
    entry = ConfigEntry(
        version=4,
        minor_version=1,
        domain=DOMAIN,
        title="test",
        data={CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "tok"},
        source="user",
        unique_id="fp",
        options={},
        discovery_keys={},
        subentries_data={},
    )
    assert await async_migrate_entry(hass, entry) is False
    hass.config_entries.async_update_entry.assert_not_called()


async def test_async_migrate_entry_v1_full_chain_preserves_options():
    hass = _migrating_hass()
    entry = ConfigEntry(
        version=1,
        minor_version=1,
        domain=DOMAIN,
        title="test",
        data={
            CONF_FINGERPRINT: "fingerprint_123",
            CONF_ACCESS_TOKEN: "token_123",
            CONF_SCAN_INTERVAL: 30,
            CONF_MIN_DIM_DURATION: 100,
            CONF_MAX_DIM_DURATION: 1500,
        },
        source="user",
        unique_id=None,
        options={},
        discovery_keys={},
        subentries_data={},
    )
    assert await async_migrate_entry(hass, entry) is True
    assert entry.version == 3
    assert entry.minor_version == 4
    assert entry.unique_id == "fingerprint_123"
    assert dict(entry.data) == {
        CONF_FINGERPRINT: "fingerprint_123",
        CONF_ACCESS_TOKEN: "token_123",
    }
    assert dict(entry.options) == {
        CONF_SCAN_INTERVAL: 30,
        CONF_INTERPOLATION_FREQUENCY: DEFAULT_INTERPOLATION_FREQUENCY,
        CONF_MIN_DIM_DURATION: 100,
        CONF_MAX_DIM_DURATION: 1500,
        CONF_CLOSED_TOLERANCE: DEFAULT_CLOSED_TOLERANCE,
        CONF_MOVING_TIMEOUT: DEFAULT_MOVING_TIMEOUT,
    }


async def test_async_migrate_entry_v1_defaults():
    hass = _migrating_hass()
    entry = ConfigEntry(
        version=1,
        minor_version=1,
        domain=DOMAIN,
        title="test",
        data={
            CONF_FINGERPRINT: "fingerprint_123",
            CONF_ACCESS_TOKEN: "token_123",
        },
        source="user",
        unique_id="test",
        options={},
        discovery_keys={},
        subentries_data={},
    )
    assert await async_migrate_entry(hass, entry) is True
    assert entry.version == 3
    assert entry.minor_version == 4
    assert dict(entry.options) == {
        CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL,
        CONF_INTERPOLATION_FREQUENCY: DEFAULT_INTERPOLATION_FREQUENCY,
        CONF_MIN_DIM_DURATION: DEFAULT_MIN_DIM_DURATION,
        CONF_MAX_DIM_DURATION: DEFAULT_MAX_DIM_DURATION,
        CONF_CLOSED_TOLERANCE: DEFAULT_CLOSED_TOLERANCE,
        CONF_MOVING_TIMEOUT: DEFAULT_MOVING_TIMEOUT,
    }


async def test_async_migrate_entry_v2_full_chain_preserves_data_and_options():
    hass = _migrating_hass()
    entry = ConfigEntry(
        version=2,
        minor_version=1,
        domain=DOMAIN,
        title="test",
        data={
            CONF_FINGERPRINT: "fingerprint_123",
            CONF_ACCESS_TOKEN: "token_123",
            CONF_LOCAL_ADDRESS: "192.168.1.1",
            CONF_FORCE_UPDATE: True,
        },
        source="user",
        unique_id=None,
        options={
            CONF_SCAN_INTERVAL: 30,
            CONF_INTERPOLATION_FREQUENCY: 3,
            CONF_MIN_DIM_DURATION: 100,
            CONF_MAX_DIM_DURATION: 1500,
        },
        discovery_keys={},
        subentries_data={},
    )
    assert await async_migrate_entry(hass, entry) is True
    assert entry.version == 3
    assert entry.minor_version == 4
    assert entry.unique_id == "fingerprint_123"
    assert dict(entry.data) == {
        CONF_FINGERPRINT: "fingerprint_123",
        CONF_ACCESS_TOKEN: "token_123",
    }
    assert dict(entry.options) == {
        CONF_LOCAL_ADDRESS: "192.168.1.1",
        CONF_SCAN_INTERVAL: 30,
        CONF_INTERPOLATION_FREQUENCY: 3,
        CONF_MIN_DIM_DURATION: 100,
        CONF_MAX_DIM_DURATION: 1500,
        CONF_CLOSED_TOLERANCE: DEFAULT_CLOSED_TOLERANCE,
        CONF_MOVING_TIMEOUT: DEFAULT_MOVING_TIMEOUT,
    }
    assert CONF_FORCE_UPDATE not in entry.options


async def test_async_migrate_entry_v3_1_adds_shutter_options():
    hass = _migrating_hass()
    entry = _v3_entry(1, {CONF_SCAN_INTERVAL: 30, CONF_LOCAL_ADDRESS: "10.0.0.1"})
    assert await async_migrate_entry(hass, entry) is True
    options = {
        CONF_SCAN_INTERVAL: 30,
        CONF_LOCAL_ADDRESS: "10.0.0.1",
        CONF_CLOSED_TOLERANCE: DEFAULT_CLOSED_TOLERANCE,
        CONF_MOVING_TIMEOUT: DEFAULT_MOVING_TIMEOUT,
    }
    assert hass.config_entries.async_update_entry.call_args_list == [
        call(entry, options=options, minor_version=2),
        call(entry, options=options, minor_version=3),
        call(entry, minor_version=4),
    ]
    assert entry.minor_version == 4


async def test_async_migrate_entry_v3_1_keeps_existing_shutter_options():
    hass = _migrating_hass()
    entry = _v3_entry(1, {CONF_CLOSED_TOLERANCE: 8, CONF_MOVING_TIMEOUT: 90})
    await async_migrate_entry(hass, entry)
    assert dict(entry.options) == {CONF_CLOSED_TOLERANCE: 8, CONF_MOVING_TIMEOUT: 90}


async def test_async_migrate_entry_v3_2_drops_force_update():
    hass = _migrating_hass()
    entry = _v3_entry(
        2, {CONF_CLOSED_TOLERANCE: 8, CONF_MOVING_TIMEOUT: 90, CONF_FORCE_UPDATE: True}
    )
    assert await async_migrate_entry(hass, entry) is True
    assert entry.minor_version == 4
    assert dict(entry.options) == {CONF_CLOSED_TOLERANCE: 8, CONF_MOVING_TIMEOUT: 90}


async def test_async_migrate_entry_v3_3_backfills_unique_id():
    hass = _migrating_hass()
    entry = _v3_entry(3, {}, unique_id=None)
    assert await async_migrate_entry(hass, entry) is True
    assert entry.minor_version == 4
    assert entry.unique_id == "fp"


async def test_async_migrate_entry_v3_3_skips_duplicate_unique_id():
    other = _v3_entry(4, {}, unique_id="fp")
    hass = _migrating_hass(existing_entries=[other])
    entry = _v3_entry(3, {}, unique_id=None)
    assert await async_migrate_entry(hass, entry) is True
    assert entry.minor_version == 4
    assert entry.unique_id is None


async def test_async_migrate_entry_v3_4_is_untouched():
    hass = _migrating_hass()
    entry = _v3_entry(4, {CONF_CLOSED_TOLERANCE: 8, CONF_MOVING_TIMEOUT: 90})
    assert await async_migrate_entry(hass, entry) is True
    hass.config_entries.async_update_entry.assert_not_called()
