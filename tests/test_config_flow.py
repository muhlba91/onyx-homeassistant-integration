"""Test for the ONYX Config Flow."""

import asyncio
from unittest.mock import ANY, AsyncMock, MagicMock, patch

import pytest
import voluptuous as vol
from aiohttp import ClientConnectionError
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntry
from homeassistant.const import (
    CONF_ACCESS_TOKEN,
    CONF_CODE,
    CONF_FORCE_UPDATE,
    CONF_SCAN_INTERVAL,
)
from homeassistant.data_entry_flow import AbortFlow
from onyx_client.enum.verify_result import VerifyResult
from onyx_client.exception.invalid_configuration import InvalidConfigurationException
from pytest_homeassistant.common import MockConfigEntry

from custom_components.hella_onyx.config_flow import (
    OnyxFlowHandler,
    OnyxOptionsFlowHandler,
    _get_options_schema,
)
from custom_components.hella_onyx.configuration import (
    Configuration,
    normalize_local_address,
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
    DOMAIN,
    MAX_ADDITIONAL_DELAY,
    MAX_CLOSED_TOLERANCE,
    MAX_DIM_DURATION,
    MAX_INTERPOLATION_FREQUENCY,
    MAX_MOVING_TIMEOUT,
    MAX_SCAN_INTERVAL,
    MIN_ADDITIONAL_DELAY,
    MIN_CLOSED_TOLERANCE,
    MIN_DIM_DURATION,
    MIN_INTERPOLATION_FREQUENCY,
    MIN_MOVING_TIMEOUT,
    MIN_SCAN_INTERVAL,
)


def _new_flow() -> OnyxFlowHandler:
    flow = OnyxFlowHandler()
    flow.hass = MagicMock()
    flow.context = {"source": "user"}
    flow.async_set_unique_id = AsyncMock()
    flow._abort_if_unique_id_configured = MagicMock()
    flow._async_abort_entries_match = MagicMock()
    return flow


class TestOnyxFlowHandler:
    def test_flow_version_matches_migration(self):
        assert OnyxFlowHandler.VERSION == 3
        assert OnyxFlowHandler.MINOR_VERSION == 4

    def test_async_get_options_flow(self):
        entry = MagicMock()
        assert isinstance(
            OnyxFlowHandler.async_get_options_flow(entry), OnyxOptionsFlowHandler
        )

    @patch("custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_show_form")
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_step_options"
    )
    async def test_async_step_user_without_data(
        self, mock_async_step_options, mock_async_show_form
    ):
        config_flow = _new_flow()
        assert config_flow._data == {}
        assert config_flow._options == {}
        assert config_flow._entry is None
        await config_flow.async_step_user()
        assert mock_async_show_form.called
        assert not mock_async_step_options.called
        _, kwargs = mock_async_show_form.call_args
        assert kwargs["step_id"] == "user"
        schema = kwargs["data_schema"].schema
        assert CONF_FINGERPRINT in schema
        assert CONF_ACCESS_TOKEN in schema
        assert CONF_CODE in schema
        assert CONF_LOCAL_ADDRESS in schema

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_step_options"
    )
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
    )
    async def test_async_step_user_with_data_exists(
        self,
        mock_async_verify_conn,
        mock_async_step_options,
    ):
        mock_async_verify_conn.return_value = VerifyResult.OK
        config_flow = _new_flow()
        config_flow._abort_if_unique_id_configured.side_effect = AbortFlow(
            "already_configured"
        )
        with pytest.raises(AbortFlow) as ex:
            await config_flow.async_step_user(
                {
                    CONF_FINGERPRINT: "finger",
                    CONF_ACCESS_TOKEN: "token",
                }
            )
        assert ex.value.reason == "already_configured"
        config_flow.async_set_unique_id.assert_awaited_once_with("finger")
        assert mock_async_verify_conn.called
        assert not mock_async_step_options.called

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
    )
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_step_options"
    )
    async def test_async_step_user_with_data_invalid_creds(
        self,
        mock_async_step_options,
        mock_async_verify_conn,
    ):
        mock_async_verify_conn.return_value = VerifyResult.UNAUTHORIZED
        config_flow = _new_flow()
        result = await config_flow.async_step_user(
            {
                CONF_FINGERPRINT: "finger",
                CONF_ACCESS_TOKEN: "token",
            }
        )
        mock_async_verify_conn.assert_called_once_with("finger", "token", None)
        assert not config_flow._abort_if_unique_id_configured.called
        assert not mock_async_step_options.called
        assert config_flow._data == {}
        token_key = next(
            k for k in result["data_schema"].schema if k == CONF_ACCESS_TOKEN
        )
        assert token_key.default is vol.UNDEFINED

    @pytest.mark.parametrize(
        "user_input",
        [
            {},
            {CONF_FINGERPRINT: "  ", CONF_ACCESS_TOKEN: "token"},
            {CONF_FINGERPRINT: "finger", CONF_ACCESS_TOKEN: "  "},
            {CONF_CODE: "  "},
        ],
    )
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
    )
    async def test_async_step_user_missing_credentials(
        self, mock_async_verify_conn, user_input
    ):
        config_flow = _new_flow()
        result = await config_flow.async_step_user(user_input)
        assert result["type"] == "form"
        assert result["errors"] == {"base": "missing_credentials"}
        assert not mock_async_verify_conn.called

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
    )
    async def test_async_step_user_invalid_local_address(self, mock_async_verify_conn):
        config_flow = _new_flow()
        result = await config_flow.async_step_user(
            {
                CONF_FINGERPRINT: "finger",
                CONF_ACCESS_TOKEN: "token",
                CONF_LOCAL_ADDRESS: "https://192.168.1.1/api",
            }
        )
        assert result["type"] == "form"
        assert result["errors"] == {CONF_LOCAL_ADDRESS: "invalid_local_address"}
        assert not mock_async_verify_conn.called
        addr_key = next(
            k for k in result["data_schema"].schema if k == CONF_LOCAL_ADDRESS
        )
        assert addr_key.description == {"suggested_value": "https://192.168.1.1/api"}

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
    )
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_step_options"
    )
    async def test_async_step_user_with_data(
        self,
        mock_async_step_options,
        mock_async_verify_conn,
    ):
        mock_async_verify_conn.return_value = VerifyResult.OK
        config_flow = _new_flow()
        await config_flow.async_step_user(
            {
                CONF_CODE: "  ",
                CONF_FINGERPRINT: "finger",
                CONF_ACCESS_TOKEN: "token",
            }
        )
        config_flow.async_set_unique_id.assert_awaited_once_with("finger")
        assert config_flow._abort_if_unique_id_configured.called
        assert config_flow._async_abort_entries_match.called
        assert mock_async_verify_conn.called
        assert mock_async_step_options.called
        assert config_flow._data == {
            CONF_FINGERPRINT: "finger",
            CONF_ACCESS_TOKEN: "token",
        }

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
    )
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_step_options"
    )
    async def test_async_step_user_empty_local_address_is_cloud(
        self,
        mock_async_step_options,
        mock_async_verify_conn,
    ):
        mock_async_verify_conn.return_value = VerifyResult.OK
        config_flow = _new_flow()
        await config_flow.async_step_user(
            {
                CONF_FINGERPRINT: "finger",
                CONF_ACCESS_TOKEN: "token",
                CONF_LOCAL_ADDRESS: "",
            }
        )
        mock_async_verify_conn.assert_called_once_with("finger", "token", None)
        assert CONF_LOCAL_ADDRESS not in config_flow._options

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
    )
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_step_options"
    )
    async def test_async_step_user_with_data_and_local_address(
        self,
        mock_async_step_options,
        mock_async_verify_conn,
    ):
        mock_async_verify_conn.return_value = VerifyResult.OK
        config_flow = _new_flow()
        await config_flow.async_step_user(
            {
                CONF_FINGERPRINT: "finger",
                CONF_ACCESS_TOKEN: "token",
                CONF_LOCAL_ADDRESS: "localhost:8443",
            }
        )
        config_flow._async_abort_entries_match.assert_called_once_with(
            {CONF_FINGERPRINT: "finger"}
        )
        mock_async_verify_conn.assert_called_once_with(
            "finger", "token", "localhost:8443"
        )
        assert mock_async_step_options.called
        assert config_flow._data == {
            CONF_FINGERPRINT: "finger",
            CONF_ACCESS_TOKEN: "token",
        }
        assert config_flow._options[CONF_LOCAL_ADDRESS] == "localhost:8443"

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
    )
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_step_options"
    )
    @patch("custom_components.hella_onyx.config_flow.authorize")
    async def test_async_step_user_with_code(
        self,
        mock_authorize,
        mock_async_step_options,
        mock_async_verify_conn,
    ):
        mock_async_verify_conn.return_value = VerifyResult.OK
        mock_auth_config = MagicMock()
        mock_auth_config.fingerprint = "finger"
        mock_auth_config.access_token = "token"
        mock_authorize.return_value = mock_auth_config

        config_flow = _new_flow()
        await config_flow.async_step_user({CONF_CODE: "code"})
        assert mock_async_verify_conn.called
        assert mock_async_step_options.called
        mock_authorize.assert_called_once_with(
            "code",
            client_session=ANY,
            local_address=None,
        )
        assert config_flow._data[CONF_FINGERPRINT] == "finger"
        assert config_flow._data[CONF_ACCESS_TOKEN] == "token"
        assert CONF_CODE not in config_flow._data

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
    )
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_step_options"
    )
    @patch("custom_components.hella_onyx.config_flow.authorize")
    async def test_async_step_user_with_code_and_local_address(
        self,
        mock_authorize,
        mock_async_step_options,
        mock_async_verify_conn,
    ):
        mock_async_verify_conn.return_value = VerifyResult.OK
        mock_auth_config = MagicMock()
        mock_auth_config.fingerprint = "finger"
        mock_auth_config.access_token = "token"
        mock_authorize.return_value = mock_auth_config

        config_flow = _new_flow()
        await config_flow.async_step_user(
            {
                CONF_CODE: "code",
                CONF_LOCAL_ADDRESS: "localhost",
            }
        )
        assert mock_async_verify_conn.called
        assert mock_async_step_options.called
        assert config_flow._data[CONF_FINGERPRINT] == "finger"
        assert config_flow._data[CONF_ACCESS_TOKEN] == "token"
        assert CONF_CODE not in config_flow._data

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
    )
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_step_options"
    )
    @patch("custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_show_form")
    @patch("custom_components.hella_onyx.config_flow.authorize")
    async def test_async_step_user_with_invalid_code(
        self,
        mock_authorize,
        mock_async_show_form,
        mock_async_step_options,
        mock_async_verify_conn,
    ):
        mock_async_verify_conn.return_value = VerifyResult.OK
        mock_authorize.return_value = None

        config_flow = _new_flow()
        await config_flow.async_step_user({CONF_CODE: "code"})
        assert not mock_async_verify_conn.called
        assert not mock_async_step_options.called
        assert mock_async_show_form.called
        _, kwargs = mock_async_show_form.call_args
        assert kwargs["errors"] == {CONF_CODE: "invalid_code"}

    @patch("custom_components.hella_onyx.config_flow.authorize")
    async def test_async_step_user_authorize_timeout(self, mock_authorize):
        async def hang(*_args, **_kwargs):
            await asyncio.Event().wait()

        mock_authorize.side_effect = hang
        config_flow = _new_flow()
        async with asyncio.timeout(2):
            with patch("custom_components.hella_onyx.config_flow.VERIFY_TIMEOUT", 0.01):
                result = await config_flow.async_step_user({CONF_CODE: "code"})
        assert result["type"] == "form"
        assert result["errors"] == {"base": "cannot_connect"}

    @patch("custom_components.hella_onyx.config_flow.create")
    async def test_async_verify_conn_timeout(self, mock_create):
        async def hang():
            await asyncio.Event().wait()

        mock_client = MagicMock()
        mock_client.verify = hang
        mock_create.return_value = mock_client
        config_flow = _new_flow()
        async with asyncio.timeout(2):
            with (
                patch("custom_components.hella_onyx.config_flow.VERIFY_TIMEOUT", 0.01),
                pytest.raises(TimeoutError),
            ):
                await config_flow._async_verify_conn("finger", "token", None)

    @pytest.mark.parametrize(
        ("exc", "expected"),
        [
            (
                InvalidConfigurationException("INVALID_LOCAL_ADDRESS"),
                {CONF_LOCAL_ADDRESS: "invalid_local_address"},
            ),
            (ClientConnectionError("down"), {"base": "cannot_connect"}),
            (TimeoutError(), {"base": "cannot_connect"}),
            (ValueError("bad"), {"base": "unknown"}),
        ],
    )
    @patch("custom_components.hella_onyx.config_flow.authorize")
    async def test_async_step_user_authorize_exceptions(
        self, mock_authorize, exc, expected
    ):
        mock_authorize.side_effect = exc
        config_flow = _new_flow()
        result = await config_flow.async_step_user({CONF_CODE: "code"})
        assert result["type"] == "form"
        assert result["errors"] == expected

    @pytest.mark.parametrize(
        ("exc", "expected"),
        [
            (
                InvalidConfigurationException("INVALID_LOCAL_ADDRESS"),
                {CONF_LOCAL_ADDRESS: "invalid_local_address"},
            ),
            (
                InvalidConfigurationException("INVALID_ACCESS_TOKEN"),
                {"base": "invalid_auth"},
            ),
            (ClientConnectionError("down"), {"base": "cannot_connect"}),
            (TimeoutError(), {"base": "cannot_connect"}),
            (ValueError("bad"), {"base": "unknown"}),
        ],
    )
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
    )
    async def test_async_step_user_verify_exceptions(
        self, mock_async_verify_conn, exc, expected
    ):
        mock_async_verify_conn.side_effect = exc
        config_flow = _new_flow()
        result = await config_flow.async_step_user(
            {CONF_FINGERPRINT: "finger", CONF_ACCESS_TOKEN: "token"}
        )
        assert result["type"] == "form"
        assert result["errors"] == expected

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
    )
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_step_options"
    )
    async def test_async_step_user_with_entry_no_data(
        self,
        mock_async_step_options,
        mock_async_verify_conn,
    ):
        config_flow = _new_flow()
        config_flow._entry = ConfigEntry(
            version=3,
            minor_version=4,
            domain=DOMAIN,
            title="finger",
            data={CONF_FINGERPRINT: "finger", CONF_ACCESS_TOKEN: "secret"},
            source="user",
            unique_id="finger",
            options={CONF_LOCAL_ADDRESS: "10.0.0.1"},
            discovery_keys={},
            subentries_data={},
        )
        result = await config_flow.async_step_user()
        assert not mock_async_verify_conn.called
        assert not mock_async_step_options.called
        schema_keys = {k.schema: k for k in result["data_schema"].schema}
        assert schema_keys[CONF_FINGERPRINT].default() == "finger"
        assert schema_keys[CONF_ACCESS_TOKEN].default is vol.UNDEFINED
        assert schema_keys[CONF_LOCAL_ADDRESS].description == {
            "suggested_value": "10.0.0.1"
        }

    @patch("custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_show_form")
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_create_entry"
    )
    async def test_async_step_options_without_data(
        self, mock_async_create_entry, mock_async_show_form
    ):
        config_flow = _new_flow()
        config_flow._options = {CONF_LOCAL_ADDRESS: "192.168.1.99"}
        await config_flow.async_step_options(None)
        assert not mock_async_create_entry.called
        assert mock_async_show_form.called
        kwargs = mock_async_show_form.call_args.kwargs
        assert kwargs["step_id"] == "options"
        schema_keys = {k.schema: k for k in kwargs["data_schema"].schema}
        assert CONF_SCAN_INTERVAL in schema_keys
        assert CONF_LOCAL_ADDRESS in schema_keys
        assert schema_keys[CONF_LOCAL_ADDRESS].description == {
            "suggested_value": "192.168.1.99"
        }
        assert CONF_ADDITIONAL_DELAY in schema_keys
        assert CONF_CLOSED_TOLERANCE in schema_keys
        assert CONF_MOVING_TIMEOUT in schema_keys
        assert CONF_MIN_DIM_DURATION in schema_keys
        assert CONF_MAX_DIM_DURATION in schema_keys
        assert CONF_INTERPOLATION_FREQUENCY in schema_keys
        assert CONF_FORCE_UPDATE not in schema_keys
        assert kwargs["errors"] == {}

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_create_entry"
    )
    async def test_async_step_options_empty_local_address(
        self, mock_async_create_entry
    ):
        config_flow = _new_flow()
        config_flow._data = {CONF_FINGERPRINT: "finger"}
        await config_flow.async_step_options(
            {
                CONF_LOCAL_ADDRESS: " ",
                CONF_SCAN_INTERVAL: 60,
                CONF_MIN_DIM_DURATION: 0,
                CONF_MAX_DIM_DURATION: 2000,
                CONF_ADDITIONAL_DELAY: 1000,
                CONF_CLOSED_TOLERANCE: 3,
                CONF_MOVING_TIMEOUT: 180,
                CONF_INTERPOLATION_FREQUENCY: 5,
            }
        )
        options = mock_async_create_entry.call_args.kwargs["options"]
        assert CONF_LOCAL_ADDRESS not in options

    async def test_async_step_options_invalid_local_address(self):
        config_flow = _new_flow()
        config_flow._data = {CONF_FINGERPRINT: "finger"}
        result = await config_flow.async_step_options(
            {
                CONF_LOCAL_ADDRESS: "https://192.168.1.1",
                CONF_SCAN_INTERVAL: 60,
            }
        )
        assert result["type"] == "form"
        assert result["errors"] == {CONF_LOCAL_ADDRESS: "invalid_local_address"}

    @patch("custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_show_form")
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_create_entry"
    )
    async def test_async_step_options_with_data(
        self, mock_async_create_entry, mock_async_show_form
    ):
        config_flow = _new_flow()
        config_flow._data = {CONF_FINGERPRINT: "finger"}
        await config_flow.async_step_options(
            {
                CONF_LOCAL_ADDRESS: None,
                CONF_SCAN_INTERVAL: 60,
                CONF_MIN_DIM_DURATION: 0,
                CONF_MAX_DIM_DURATION: 2000,
                CONF_ADDITIONAL_DELAY: 1000,
                CONF_CLOSED_TOLERANCE: 3,
                CONF_MOVING_TIMEOUT: 180,
                CONF_INTERPOLATION_FREQUENCY: 5,
            }
        )
        assert mock_async_create_entry.called
        assert not mock_async_show_form.called
        entry_kwargs = mock_async_create_entry.call_args.kwargs
        assert entry_kwargs["title"] == "finger"
        assert entry_kwargs["data"] == {CONF_FINGERPRINT: "finger"}
        assert entry_kwargs["options"][CONF_SCAN_INTERVAL] == 60
        assert entry_kwargs["options"][CONF_MIN_DIM_DURATION] == 0
        assert entry_kwargs["options"][CONF_MAX_DIM_DURATION] == 2000
        assert entry_kwargs["options"][CONF_ADDITIONAL_DELAY] == 1000
        assert entry_kwargs["options"][CONF_CLOSED_TOLERANCE] == 3
        assert entry_kwargs["options"][CONF_MOVING_TIMEOUT] == 180
        assert CONF_FORCE_UPDATE not in entry_kwargs["options"]
        assert entry_kwargs["options"][CONF_INTERPOLATION_FREQUENCY] == 5
        assert CONF_LOCAL_ADDRESS not in entry_kwargs["options"]

    @patch("custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_show_form")
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_create_entry"
    )
    async def test_async_step_options_with_data_and_local_address(
        self, mock_async_create_entry, mock_async_show_form
    ):
        config_flow = _new_flow()
        config_flow._data = {CONF_FINGERPRINT: "finger"}
        await config_flow.async_step_options(
            {
                CONF_LOCAL_ADDRESS: "192.168.1.1",
                CONF_SCAN_INTERVAL: 60,
                CONF_MIN_DIM_DURATION: 0,
                CONF_MAX_DIM_DURATION: 2000,
                CONF_ADDITIONAL_DELAY: 1000,
                CONF_CLOSED_TOLERANCE: 3,
                CONF_MOVING_TIMEOUT: 180,
                CONF_INTERPOLATION_FREQUENCY: 5,
            }
        )
        assert mock_async_create_entry.called
        assert not mock_async_show_form.called
        entry_kwargs = mock_async_create_entry.call_args.kwargs
        assert entry_kwargs["title"] == "finger"
        assert entry_kwargs["data"] == {CONF_FINGERPRINT: "finger"}
        assert entry_kwargs["options"][CONF_LOCAL_ADDRESS] == "192.168.1.1"
        assert entry_kwargs["options"][CONF_SCAN_INTERVAL] == 60
        assert CONF_FORCE_UPDATE not in entry_kwargs["options"]

    @patch("custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_step_user")
    async def test_async_step_reauth(self, mock_async_step_user):
        config_flow = _new_flow()
        config_flow.context = {"source": SOURCE_REAUTH, "entry_id": "finger"}
        await config_flow.async_step_reauth({})
        assert mock_async_step_user.called
        config_flow.hass.config_entries.async_get_known_entry.assert_called_once_with(
            "finger"
        )
        assert (
            config_flow._entry
            == config_flow.hass.config_entries.async_get_known_entry.return_value
        )

    @patch("onyx_client.client.OnyxClient.verify")
    async def test_async_verify_conn(self, mock_verify):
        config_flow = _new_flow()
        await config_flow._async_verify_conn("finger", "token", None)
        assert mock_verify.called

    @patch("onyx_client.client.OnyxClient.verify")
    async def test_async_verify_conn_local_address(self, mock_verify):
        config_flow = _new_flow()
        await config_flow._async_verify_conn("finger", "token", "192.168.1.1")
        assert mock_verify.called

    @patch("custom_components.hella_onyx.config_flow.create")
    async def test_async_verify_conn_passes_fingerprint_not_none(self, mock_create):
        mock_client = MagicMock()
        mock_client.verify = AsyncMock(return_value=VerifyResult.OK)
        mock_create.return_value = mock_client

        config_flow = _new_flow()
        await config_flow._async_verify_conn("finger", "token", None)

        _, kwargs = mock_create.call_args
        assert kwargs["fingerprint"] == "finger"

    @patch("custom_components.hella_onyx.config_flow.async_get_clientsession")
    @patch("custom_components.hella_onyx.config_flow.create")
    async def test_async_verify_conn_uses_verified_client_session(
        self, mock_create, mock_session
    ):
        mock_client = MagicMock()
        mock_client.verify = AsyncMock(return_value=VerifyResult.OK)
        mock_create.return_value = mock_client

        config_flow = _new_flow()
        await config_flow._async_verify_conn("finger", "token", "192.168.1.1")

        mock_session.assert_called_once_with(config_flow.hass)
        _, kwargs = mock_create.call_args
        assert kwargs["access_token"] == "token"
        assert kwargs["local_address"] == "192.168.1.1"
        assert kwargs["client_session"] == mock_session.return_value

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
    )
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_step_options"
    )
    @patch("custom_components.hella_onyx.config_flow.async_get_clientsession")
    @patch("custom_components.hella_onyx.config_flow.authorize")
    async def test_async_step_user_with_code_uses_verified_client_session(
        self,
        mock_authorize,
        mock_session,
        mock_async_step_options,
        mock_async_verify_conn,
    ):
        mock_async_verify_conn.return_value = VerifyResult.OK
        mock_auth_config = MagicMock()
        mock_auth_config.fingerprint = "finger"
        mock_auth_config.access_token = "token"
        mock_authorize.return_value = mock_auth_config

        config_flow = _new_flow()
        await config_flow.async_step_user(
            {CONF_CODE: "code", CONF_LOCAL_ADDRESS: "192.168.1.1"}
        )

        mock_session.assert_called_once_with(config_flow.hass)
        args, kwargs = mock_authorize.call_args
        assert args[0] == "code"
        assert kwargs["local_address"] == "192.168.1.1"
        assert kwargs["client_session"] == mock_session.return_value

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
    )
    @patch("custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_show_form")
    async def test_async_step_user_invalid_conn_sets_error_value(
        self,
        mock_async_show_form,
        mock_async_verify_conn,
    ):
        for result, error in (
            (VerifyResult.UNREACHABLE, "cannot_connect"),
            (VerifyResult.UNAUTHORIZED, "invalid_auth"),
            (VerifyResult.VERSION_UNSUPPORTED, "api_version_unsupported"),
            ("unexpected", "unknown"),
        ):
            mock_async_verify_conn.return_value = result

            config_flow = _new_flow()
            await config_flow.async_step_user(
                {CONF_FINGERPRINT: "finger", CONF_ACCESS_TOKEN: "token"}
            )
            _, kwargs = mock_async_show_form.call_args
            assert kwargs["errors"] == {"base": error}

    @patch("custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_show_form")
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_create_entry"
    )
    async def test_async_step_options_initializes_options_as_dict(
        self, mock_create, mock_show
    ):
        config_flow = _new_flow()
        config_flow._data = {CONF_FINGERPRINT: "finger"}
        await config_flow.async_step_options(
            {
                CONF_LOCAL_ADDRESS: None,
                CONF_SCAN_INTERVAL: 60,
                CONF_MIN_DIM_DURATION: 0,
                CONF_MAX_DIM_DURATION: 2000,
                CONF_ADDITIONAL_DELAY: 0,
                CONF_CLOSED_TOLERANCE: 3,
                CONF_MOVING_TIMEOUT: 180,
                CONF_INTERPOLATION_FREQUENCY: 5000,
            }
        )
        assert mock_create.called
        entry_kwargs = mock_create.call_args.kwargs
        assert isinstance(entry_kwargs["options"], dict)
        assert (
            entry_kwargs["options"][CONF_INTERPOLATION_FREQUENCY]
            == MAX_INTERPOLATION_FREQUENCY
        )

    @pytest.mark.parametrize(
        "closed_tolerance,moving_timeout,expected_tolerance,expected_timeout",
        [
            (-5, 1, MIN_CLOSED_TOLERANCE, MIN_MOVING_TIMEOUT),
            (5, 300, 5, 300),
            (500, 100000, MAX_CLOSED_TOLERANCE, MAX_MOVING_TIMEOUT),
        ],
    )
    @patch("custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_show_form")
    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_create_entry"
    )
    async def test_async_step_options_clamps_shutter_options(
        self,
        mock_async_create_entry,
        mock_async_show_form,
        closed_tolerance,
        moving_timeout,
        expected_tolerance,
        expected_timeout,
    ):
        config_flow = _new_flow()
        config_flow._data = {CONF_FINGERPRINT: "finger"}
        await config_flow.async_step_options(
            {
                CONF_LOCAL_ADDRESS: None,
                CONF_SCAN_INTERVAL: 60,
                CONF_MIN_DIM_DURATION: 0,
                CONF_MAX_DIM_DURATION: 2000,
                CONF_ADDITIONAL_DELAY: 1000,
                CONF_CLOSED_TOLERANCE: closed_tolerance,
                CONF_MOVING_TIMEOUT: moving_timeout,
                CONF_INTERPOLATION_FREQUENCY: 5,
            }
        )
        options = mock_async_create_entry.call_args.kwargs["options"]
        assert options[CONF_CLOSED_TOLERANCE] == expected_tolerance
        assert options[CONF_MOVING_TIMEOUT] == expected_timeout

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_create_entry"
    )
    async def test_async_step_options_clamps_all_bounds_and_dim_order(
        self, mock_async_create_entry
    ):
        config_flow = _new_flow()
        config_flow._data = {CONF_FINGERPRINT: "finger"}
        await config_flow.async_step_options(
            {
                CONF_SCAN_INTERVAL: 9999,
                CONF_ADDITIONAL_DELAY: 99999,
                CONF_INTERPOLATION_FREQUENCY: -3,
                CONF_CLOSED_TOLERANCE: 3,
                CONF_MOVING_TIMEOUT: 180,
                CONF_MIN_DIM_DURATION: 3000,
                CONF_MAX_DIM_DURATION: 1000,
            }
        )
        options = mock_async_create_entry.call_args.kwargs["options"]
        assert options[CONF_SCAN_INTERVAL] == MAX_SCAN_INTERVAL
        assert options[CONF_ADDITIONAL_DELAY] == MAX_ADDITIONAL_DELAY
        assert options[CONF_INTERPOLATION_FREQUENCY] == MIN_INTERPOLATION_FREQUENCY
        assert options[CONF_MIN_DIM_DURATION] == 3000
        assert options[CONF_MAX_DIM_DURATION] == 3000
        assert all(isinstance(v, int) for v in options.values())

    @patch("custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_step_user")
    async def test_async_step_reauth_forwards_data_not_none(self, mock_async_step_user):
        config_flow = _new_flow()
        config_flow.context = {"source": SOURCE_REAUTH, "entry_id": "eid"}
        data = {CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "tok"}
        await config_flow.async_step_reauth(data)
        mock_async_step_user.assert_called_once_with(data)
        assert mock_async_step_user.call_args[0][0] is not None

    @patch(
        "custom_components.hella_onyx.config_flow.OnyxFlowHandler.async_create_entry"
    )
    async def test_async_step_options_clears_address_of_user_step(self, mock_create):
        config_flow = _new_flow()
        config_flow._data = {CONF_FINGERPRINT: "finger"}
        config_flow._options = {CONF_LOCAL_ADDRESS: "10.0.0.1"}
        await config_flow.async_step_options(
            _get_options_schema(config_flow._options)({})
        )
        assert CONF_LOCAL_ADDRESS not in mock_create.call_args.kwargs["options"]
        assert CONF_LOCAL_ADDRESS not in config_flow._options


def _new_options_flow(mock_hass, options=None) -> OnyxOptionsFlowHandler:
    entry = MagicMock()
    entry.title = "finger"
    entry.options = options if options is not None else {}
    mock_hass.config_entries.async_get_known_entry.return_value = entry
    options_flow = OnyxOptionsFlowHandler()
    options_flow.hass = mock_hass
    options_flow.handler = "entry_id"
    return options_flow


class TestOnyxOptionsFlowHandler:
    @patch("homeassistant.core.HomeAssistant")
    async def test_async_step_init_without_data(self, mock_hass):
        options_flow = _new_options_flow(
            mock_hass,
            {
                CONF_SCAN_INTERVAL: 10,
                CONF_MIN_DIM_DURATION: 0,
                CONF_MAX_DIM_DURATION: 100,
                CONF_INTERPOLATION_FREQUENCY: 5,
            },
        )
        form = await options_flow.async_step_init()
        assert form is not None
        assert "title" not in form
        assert "min_dim_duration" in form["data_schema"].schema
        assert "additional_delay" in form["data_schema"].schema
        assert "scan_interval" in form["data_schema"].schema
        assert CONF_FORCE_UPDATE not in form["data_schema"].schema

    @patch("homeassistant.core.HomeAssistant")
    async def test_async_step_init_with_data(self, mock_hass):
        options_flow = _new_options_flow(mock_hass, {CONF_SCAN_INTERVAL: 10})
        user_input = {
            CONF_SCAN_INTERVAL: 100,
            CONF_INTERPOLATION_FREQUENCY: 5,
            CONF_ADDITIONAL_DELAY: 10,
            CONF_CLOSED_TOLERANCE: 3,
            CONF_MOVING_TIMEOUT: 180,
            CONF_MIN_DIM_DURATION: 10,
            CONF_MAX_DIM_DURATION: 10,
        }
        form = await options_flow.async_step_init(user_input)
        assert form is not None
        assert form["title"] == "finger"
        assert form["data"] == user_input

    @patch("homeassistant.core.HomeAssistant")
    async def test_async_step_init_clamps_and_rejects_invalid_address(self, mock_hass):
        options_flow = _new_options_flow(mock_hass)
        form = await options_flow.async_step_init(
            {CONF_LOCAL_ADDRESS: "https://10.0.0.1", CONF_SCAN_INTERVAL: 100}
        )
        assert form["type"] == "form"
        assert form["errors"] == {CONF_LOCAL_ADDRESS: "invalid_local_address"}

        result = await options_flow.async_step_init(
            {
                CONF_SCAN_INTERVAL: -10,
                CONF_MIN_DIM_DURATION: 500,
                CONF_MAX_DIM_DURATION: 100,
            }
        )
        assert result["data"][CONF_SCAN_INTERVAL] == MIN_SCAN_INTERVAL
        assert result["data"][CONF_MIN_DIM_DURATION] == 500
        assert result["data"][CONF_MAX_DIM_DURATION] == 500

    @pytest.mark.parametrize(
        ("value", "expected"), [("", None), ("  ", None), (" 10.0.0.1 ", "10.0.0.1")]
    )
    @patch("homeassistant.core.HomeAssistant")
    async def test_async_step_init_normalizes_local_address(
        self, mock_hass, value, expected
    ):
        options_flow = _new_options_flow(mock_hass)
        result = await options_flow.async_step_init(
            {CONF_LOCAL_ADDRESS: value, CONF_SCAN_INTERVAL: 100}
        )
        assert result["data"][CONF_SCAN_INTERVAL] == 100
        assert result["data"].get(CONF_LOCAL_ADDRESS) == expected
        if expected is None:
            assert CONF_LOCAL_ADDRESS not in result["data"]

    @patch("homeassistant.core.HomeAssistant")
    async def test_async_step_init_cleared_local_address_is_cloud(self, mock_hass):
        options_flow = _new_options_flow(mock_hass, {CONF_LOCAL_ADDRESS: "10.0.0.1"})
        form = await options_flow.async_step_init()
        # the stored address is only suggested, so it can be cleared
        key = next(k for k in form["data_schema"].schema if k == CONF_LOCAL_ADDRESS)
        assert key.description == {"suggested_value": "10.0.0.1"}
        submitted = form["data_schema"]({})
        assert CONF_LOCAL_ADDRESS not in submitted
        result = await options_flow.async_step_init(submitted)
        assert CONF_LOCAL_ADDRESS not in result["data"]
        assert (
            Configuration(
                1,
                2,
                3,
                4,
                5,
                6,
                7,
                "f",
                "t",
                normalize_local_address(result["data"].get(CONF_LOCAL_ADDRESS)),
            ).is_local
            is False
        )

    @patch("homeassistant.core.HomeAssistant")
    async def test_async_step_init_stored_none_still_works(self, mock_hass):
        options_flow = _new_options_flow(mock_hass, {CONF_LOCAL_ADDRESS: None})
        form = await options_flow.async_step_init()
        submitted = form["data_schema"]({})
        result = await options_flow.async_step_init(submitted)
        assert CONF_LOCAL_ADDRESS not in result["data"]

    @patch("homeassistant.core.HomeAssistant")
    async def test_async_step_init_keeps_submitted_local_address(self, mock_hass):
        options_flow = _new_options_flow(mock_hass)
        result = await options_flow.async_step_init({CONF_LOCAL_ADDRESS: "10.0.0.1"})
        assert result["data"][CONF_LOCAL_ADDRESS] == "10.0.0.1"


class TestGetOptionsSchema:
    def test_get_options_schema_defaults_and_selectors(self):
        schema = _get_options_schema(None)
        field_map = {k.schema: (k, v) for k, v in schema.schema.items()}

        assert CONF_LOCAL_ADDRESS in field_map
        assert CONF_INTERPOLATION_FREQUENCY in field_map
        k_interp, v_interp = field_map[CONF_INTERPOLATION_FREQUENCY]
        assert k_interp.default() == DEFAULT_INTERPOLATION_FREQUENCY
        assert v_interp.config["min"] == MIN_INTERPOLATION_FREQUENCY
        assert v_interp.config["max"] == MAX_INTERPOLATION_FREQUENCY

        assert CONF_ADDITIONAL_DELAY in field_map
        k_delay, v_delay = field_map[CONF_ADDITIONAL_DELAY]
        assert k_delay.default() == DEFAULT_ADDITIONAL_DELAY
        assert v_delay.config["min"] == MIN_ADDITIONAL_DELAY
        assert v_delay.config["max"] == MAX_ADDITIONAL_DELAY

        assert CONF_CLOSED_TOLERANCE in field_map
        k_tolerance, v_tolerance = field_map[CONF_CLOSED_TOLERANCE]
        assert k_tolerance.default() == DEFAULT_CLOSED_TOLERANCE
        assert v_tolerance.config["min"] == MIN_CLOSED_TOLERANCE
        assert v_tolerance.config["max"] == MAX_CLOSED_TOLERANCE

        assert CONF_MOVING_TIMEOUT in field_map
        k_timeout, v_timeout = field_map[CONF_MOVING_TIMEOUT]
        assert k_timeout.default() == DEFAULT_MOVING_TIMEOUT
        assert v_timeout.config["min"] == MIN_MOVING_TIMEOUT
        assert v_timeout.config["max"] == MAX_MOVING_TIMEOUT

        assert CONF_MIN_DIM_DURATION in field_map
        k_min_dim, v_min_dim = field_map[CONF_MIN_DIM_DURATION]
        assert k_min_dim.default() == DEFAULT_MIN_DIM_DURATION
        assert v_min_dim.config["min"] == MIN_DIM_DURATION
        assert v_min_dim.config["max"] == MAX_DIM_DURATION

        assert CONF_MAX_DIM_DURATION in field_map
        k_max_dim, v_max_dim = field_map[CONF_MAX_DIM_DURATION]
        assert k_max_dim.default() == DEFAULT_MAX_DIM_DURATION
        assert v_max_dim.config["min"] == MIN_DIM_DURATION
        assert v_max_dim.config["max"] == MAX_DIM_DURATION

        assert CONF_SCAN_INTERVAL in field_map
        k_scan, v_scan = field_map[CONF_SCAN_INTERVAL]
        assert k_scan.default() == DEFAULT_SCAN_INTERVAL
        assert v_scan.config["min"] == MIN_SCAN_INTERVAL
        assert v_scan.config["max"] == MAX_SCAN_INTERVAL

        assert CONF_FORCE_UPDATE not in field_map

    def test_get_options_schema_custom_data(self):
        custom = {
            CONF_LOCAL_ADDRESS: "10.0.0.1",
            CONF_INTERPOLATION_FREQUENCY: 10,
            CONF_ADDITIONAL_DELAY: 500,
            CONF_CLOSED_TOLERANCE: 7,
            CONF_MOVING_TIMEOUT: 42,
            CONF_MIN_DIM_DURATION: 100,
            CONF_MAX_DIM_DURATION: 3000,
            CONF_SCAN_INTERVAL: 15,
        }
        schema = _get_options_schema(custom)
        field_map = {k.schema: (k, v) for k, v in schema.schema.items()}
        assert field_map[CONF_LOCAL_ADDRESS][0].description == {
            "suggested_value": "10.0.0.1"
        }
        assert field_map[CONF_INTERPOLATION_FREQUENCY][0].default() == 10
        assert field_map[CONF_ADDITIONAL_DELAY][0].default() == 500
        assert field_map[CONF_CLOSED_TOLERANCE][0].default() == 7
        assert field_map[CONF_MOVING_TIMEOUT][0].default() == 42
        assert field_map[CONF_MIN_DIM_DURATION][0].default() == 100
        assert field_map[CONF_MAX_DIM_DURATION][0].default() == 3000
        assert field_map[CONF_SCAN_INTERVAL][0].default() == 15

    def test_get_options_schema_stored_none_local_address(self):
        schema = _get_options_schema({CONF_LOCAL_ADDRESS: None})
        assert CONF_LOCAL_ADDRESS not in schema({})

    def test_get_options_schema_local_address_is_not_a_default(self):
        schema = _get_options_schema({CONF_LOCAL_ADDRESS: "10.0.0.1"})
        assert CONF_LOCAL_ADDRESS not in schema({})
        assert (
            schema({CONF_LOCAL_ADDRESS: "10.0.0.2"})[CONF_LOCAL_ADDRESS] == "10.0.0.2"
        )


class TestReauthRealHass:
    async def _start(self, hass, options):
        entry = MockConfigEntry(
            domain=DOMAIN,
            version=3,
            minor_version=4,
            unique_id="fp",
            data={CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "tok"},
            options=options,
        )
        entry.add_to_hass(hass)
        with (
            patch(
                "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn",
                return_value=VerifyResult.OK,
            ) as verify,
            patch.object(hass.config_entries, "async_schedule_reload") as reload,
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
                data=dict(entry.data),
            )
            await hass.async_block_till_done()
        return entry, result, verify, reload

    async def test_reauth_keeps_local_address_and_options(self, hass):
        options = {CONF_LOCAL_ADDRESS: "10.0.0.7", CONF_SCAN_INTERVAL: 77}
        entry, result, verify, reload = await self._start(hass, options)
        assert result["type"] == "abort"
        assert result["reason"] == "reauth_successful"
        verify.assert_awaited_once_with("fp", "tok", "10.0.0.7")
        reload.assert_called_once_with(entry.entry_id)
        assert entry.options == options
        assert entry.data == {CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "tok"}

    async def test_reauth_without_local_address(self, hass):
        entry, result, verify, _reload = await self._start(
            hass, {CONF_SCAN_INTERVAL: 77}
        )
        assert result["reason"] == "reauth_successful"
        verify.assert_awaited_once_with("fp", "tok", None)
        assert entry.options == {CONF_SCAN_INTERVAL: 77}

    async def test_reauth_wrong_account_aborts(self, hass):
        entry = MockConfigEntry(
            domain=DOMAIN,
            version=3,
            minor_version=4,
            unique_id="fp",
            data={CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "tok"},
            options={},
        )
        entry.add_to_hass(hass)
        with patch(
            "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn",
            return_value=VerifyResult.UNAUTHORIZED,
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
                data=dict(entry.data),
            )
        with patch(
            "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn",
            return_value=VerifyResult.OK,
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                {CONF_FINGERPRINT: "other_fp", CONF_ACCESS_TOKEN: "tok2"},
            )
        assert result["type"] == "abort"
        assert result["reason"] == "wrong_account"
        assert entry.data == {CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "tok"}

    async def test_reauth_without_unique_id_checks_fingerprint(self, hass):
        entry = MockConfigEntry(
            domain=DOMAIN,
            version=3,
            minor_version=4,
            unique_id=None,
            data={CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "tok"},
            options={},
        )
        entry.add_to_hass(hass)
        with patch(
            "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn",
            return_value=VerifyResult.UNAUTHORIZED,
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
                data=dict(entry.data),
            )
        with patch(
            "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn",
            return_value=VerifyResult.OK,
        ):
            mismatch = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                {CONF_FINGERPRINT: "other_fp", CONF_ACCESS_TOKEN: "tok2"},
            )
        assert mismatch["type"] == "abort"
        assert mismatch["reason"] == "wrong_account"

        with (
            patch(
                "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn",
                return_value=VerifyResult.OK,
            ),
            patch.object(hass.config_entries, "async_schedule_reload"),
        ):
            matched = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
                data={CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "tok2"},
            )
            await hass.async_block_till_done()
        assert matched["type"] == "abort"
        assert matched["reason"] == "reauth_successful"
        assert entry.data == {CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "tok2"}

    async def test_reauth_failure_preserves_submitted_input_and_hides_token(self, hass):
        entry = MockConfigEntry(
            domain=DOMAIN,
            version=3,
            minor_version=4,
            unique_id="fp",
            data={CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "tok"},
            options={CONF_LOCAL_ADDRESS: "10.0.0.7", CONF_SCAN_INTERVAL: 77},
        )
        entry.add_to_hass(hass)
        with patch(
            "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn",
            return_value=VerifyResult.UNAUTHORIZED,
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
                data=dict(entry.data),
            )
        assert result["type"] == "form"
        assert result["errors"]["base"] == "invalid_auth"
        schema_keys = {k.schema: k for k in result["data_schema"].schema}
        assert schema_keys[CONF_ACCESS_TOKEN].default is vol.UNDEFINED
        assert entry.options == {CONF_LOCAL_ADDRESS: "10.0.0.7", CONF_SCAN_INTERVAL: 77}

        with patch(
            "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn",
            return_value=VerifyResult.UNREACHABLE,
        ):
            failed = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                {
                    CONF_FINGERPRINT: "fp",
                    CONF_ACCESS_TOKEN: "tok2",
                    CONF_LOCAL_ADDRESS: "10.0.0.9",
                },
            )
        failed_keys = {k.schema: k for k in failed["data_schema"].schema}
        assert failed_keys[CONF_LOCAL_ADDRESS].description == {
            "suggested_value": "10.0.0.9"
        }
        assert failed_keys[CONF_ACCESS_TOKEN].default is vol.UNDEFINED

        # the user can still clear the address in the form; other options stay
        with (
            patch(
                "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn",
                return_value=VerifyResult.OK,
            ) as verify,
            patch.object(hass.config_entries, "async_schedule_reload"),
        ):
            result = await hass.config_entries.flow.async_configure(
                failed["flow_id"],
                {CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "tok2"},
            )
            await hass.async_block_till_done()
        assert result["reason"] == "reauth_successful"
        verify.assert_awaited_once_with("fp", "tok2", None)
        assert entry.options == {CONF_SCAN_INTERVAL: 77}
        assert entry.data[CONF_ACCESS_TOKEN] == "tok2"

    async def test_reauth_blank_token_reuses_stored_token_for_same_fingerprint(
        self, hass
    ):
        entry = MockConfigEntry(
            domain=DOMAIN,
            version=3,
            minor_version=4,
            unique_id="fp",
            data={CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "stored_tok"},
            options={CONF_LOCAL_ADDRESS: "10.0.0.7", CONF_SCAN_INTERVAL: 77},
        )
        entry.add_to_hass(hass)
        with patch(
            "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn",
            return_value=VerifyResult.UNREACHABLE,
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
                data=dict(entry.data),
            )
        assert result["type"] == "form"
        schema_keys = {k.schema: k for k in result["data_schema"].schema}
        assert schema_keys[CONF_ACCESS_TOKEN].default is vol.UNDEFINED

        with (
            patch(
                "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn",
                return_value=VerifyResult.OK,
            ) as verify,
            patch.object(hass.config_entries, "async_schedule_reload"),
        ):
            updated = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                {CONF_FINGERPRINT: "fp", CONF_LOCAL_ADDRESS: "10.0.0.9"},
            )
            await hass.async_block_till_done()
        assert updated["type"] == "abort"
        assert updated["reason"] == "reauth_successful"
        verify.assert_awaited_once_with("fp", "stored_tok", "10.0.0.9")
        assert entry.data == {CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "stored_tok"}
        assert entry.options == {CONF_LOCAL_ADDRESS: "10.0.0.9", CONF_SCAN_INTERVAL: 77}

    async def test_reauth_blank_token_rejected_when_fingerprint_changes(self, hass):
        entry = MockConfigEntry(
            domain=DOMAIN,
            version=3,
            minor_version=4,
            unique_id="fp",
            data={CONF_FINGERPRINT: "fp", CONF_ACCESS_TOKEN: "stored_tok"},
            options={},
        )
        entry.add_to_hass(hass)
        with patch(
            "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn",
            return_value=VerifyResult.UNAUTHORIZED,
        ):
            result = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
                data=dict(entry.data),
            )
        with patch(
            "custom_components.hella_onyx.config_flow.OnyxFlowHandler._async_verify_conn"
        ) as verify:
            failed = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                {CONF_FINGERPRINT: "other_fp"},
            )
        assert failed["type"] == "form"
        assert failed["errors"] == {"base": "missing_credentials"}
        assert not verify.called
