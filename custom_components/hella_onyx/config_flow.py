"""Config flow for the ONYX integration."""

import asyncio
import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from aiohttp import ClientError
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import (
    CONF_ACCESS_TOKEN,
    CONF_CODE,
    CONF_SCAN_INTERVAL,
)
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from onyx_client.authorizer import authorize
from onyx_client.client import create
from onyx_client.enum.verify_result import VerifyResult
from onyx_client.exception.invalid_configuration import InvalidConfigurationException
from onyx_client.utils.sanitize import describe_exception, protect

from .configuration import normalize_local_address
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
    VERIFY_TIMEOUT,
)

_LOGGER = protect(logging.getLogger(__name__))

VERIFY_ERRORS = {
    VerifyResult.UNREACHABLE: "cannot_connect",
    VerifyResult.UNAUTHORIZED: "invalid_auth",
    VerifyResult.VERSION_UNSUPPORTED: "api_version_unsupported",
}


class OnyxFlowHandler(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for ONYX."""

    VERSION = 3
    MINOR_VERSION = 4

    def __init__(self) -> None:
        """Initialize the config flow handler."""
        self._data: dict[str, Any] = {}
        self._options: dict[str, Any] = {}
        self._entry: ConfigEntry | None = None

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> OnyxOptionsFlowHandler:
        """Get the options flow for this handler.

        config_entry: the config entry being configured"""
        return OnyxOptionsFlowHandler()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a flow initiated by the user.

        user_input: submitted credentials and optional local address"""
        errors: dict[str, str] = {}
        data: dict[str, Any] = {}
        options: dict[str, Any] = {}

        if user_input is not None:
            data.update(user_input)
            options.update(self._options)

            raw_local_address = user_input.get(CONF_LOCAL_ADDRESS)
            local_address: str | None = None
            try:
                local_address = normalize_local_address(raw_local_address)
                _store_local_address(options, local_address)
            except InvalidConfigurationException:
                errors[CONF_LOCAL_ADDRESS] = "invalid_local_address"
                if isinstance(raw_local_address, str):
                    options[CONF_LOCAL_ADDRESS] = raw_local_address
            data.pop(CONF_LOCAL_ADDRESS, None)
            data.pop(CONF_CODE, None)

            fingerprint = _strip_value(user_input.get(CONF_FINGERPRINT))
            token = _strip_value(user_input.get(CONF_ACCESS_TOKEN))
            code = _strip_value(user_input.get(CONF_CODE))
            if (
                self._entry is not None
                and code is None
                and token is None
                and fingerprint is not None
                and fingerprint == self._entry.data.get(CONF_FINGERPRINT)
            ):
                token = _strip_value(self._entry.data.get(CONF_ACCESS_TOKEN))

            if not errors:
                if code is not None:
                    try:
                        async with asyncio.timeout(VERIFY_TIMEOUT):
                            config = await authorize(
                                code,
                                client_session=async_get_clientsession(self.hass),
                                local_address=local_address,
                            )
                    except InvalidConfigurationException:
                        errors[CONF_LOCAL_ADDRESS] = "invalid_local_address"
                    except (ClientError, TimeoutError) as ex:
                        _LOGGER.warning(
                            "authorization failed: %s", describe_exception(ex)
                        )
                        errors["base"] = "cannot_connect"
                    except ValueError as ex:
                        _LOGGER.warning(
                            "authorization failed: %s", describe_exception(ex)
                        )
                        errors["base"] = "unknown"
                    else:
                        if config is not None and config.fingerprint:
                            fingerprint = config.fingerprint
                            token = config.access_token
                            data[CONF_FINGERPRINT] = fingerprint
                            data[CONF_ACCESS_TOKEN] = token
                        else:
                            errors[CONF_CODE] = "invalid_code"
                elif fingerprint is None or token is None:
                    errors["base"] = "missing_credentials"
                else:
                    data[CONF_FINGERPRINT] = fingerprint
                    data[CONF_ACCESS_TOKEN] = token

            if not errors:
                try:
                    result = await self._async_verify_conn(
                        fingerprint, token, local_address
                    )
                except InvalidConfigurationException as ex:
                    if str(ex) == "INVALID_LOCAL_ADDRESS":
                        errors[CONF_LOCAL_ADDRESS] = "invalid_local_address"
                    else:
                        errors["base"] = "invalid_auth"
                except (ClientError, TimeoutError) as ex:
                    _LOGGER.warning("verification failed: %s", describe_exception(ex))
                    errors["base"] = "cannot_connect"
                except ValueError as ex:
                    _LOGGER.warning("verification failed: %s", describe_exception(ex))
                    errors["base"] = "unknown"
                else:
                    if result != VerifyResult.OK:
                        errors["base"] = VERIFY_ERRORS.get(result, "unknown")

            if not errors:
                entry_data = {
                    CONF_FINGERPRINT: fingerprint,
                    CONF_ACCESS_TOKEN: token,
                }
                if self._entry:
                    if self._entry.unique_id is not None:
                        await self.async_set_unique_id(fingerprint)
                        self._abort_if_unique_id_mismatch(reason="wrong_account")
                    elif fingerprint != self._entry.data.get(CONF_FINGERPRINT):
                        return self.async_abort(reason="wrong_account")
                    return self.async_update_reload_and_abort(
                        self._entry, data=entry_data, options=options
                    )

                await self.async_set_unique_id(fingerprint)
                self._abort_if_unique_id_configured()
                self._async_abort_entries_match({CONF_FINGERPRINT: fingerprint})

                self._data.update(entry_data)
                self._options.update(options)
                return await self.async_step_options()
        elif self._entry:
            data.update(self._entry.data)
            options.update(self._entry.options)

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_CODE): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD
                        )
                    ),
                    vol.Optional(
                        CONF_FINGERPRINT,
                        default=data.get(CONF_FINGERPRINT, vol.UNDEFINED),
                    ): selector.TextSelector(
                        selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
                    ),
                    vol.Optional(CONF_ACCESS_TOKEN): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD
                        )
                    ),
                    vol.Optional(
                        CONF_LOCAL_ADDRESS,
                        description={
                            "suggested_value": options.get(CONF_LOCAL_ADDRESS)
                        },
                    ): selector.TextSelector(
                        selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_options(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle an options flow initiated by the user.

        user_input: submitted device and polling options"""
        errors: dict[str, str] = {}
        form_data = dict(self._options)

        if user_input is not None:
            try:
                options = _normalize_options(user_input)
            except InvalidConfigurationException:
                errors[CONF_LOCAL_ADDRESS] = "invalid_local_address"
                form_data.update(user_input)
            else:
                # the address is not a default, so a cleared one is not submitted
                self._options.pop(CONF_LOCAL_ADDRESS, None)
                self._options.update(options)

                return self.async_create_entry(
                    title=self._data[CONF_FINGERPRINT],
                    data=self._data,
                    options=options,
                )

        return self.async_show_form(
            step_id="options",
            data_schema=_get_options_schema(data=form_data),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle initiation of re-authentication.

        entry_data: the existing config entry data"""
        self._entry = self._get_reauth_entry()
        # the entry data holds no local address and all options must survive: seed
        # both from the entry, so the credentials are verified against the stored
        # address and the entry stays on the local API; the form still lets the
        # user change or clear the address
        self._options = dict(self._entry.options)
        user_input = dict(entry_data)
        stored_address = self._options.get(CONF_LOCAL_ADDRESS)
        if stored_address:
            user_input.setdefault(CONF_LOCAL_ADDRESS, stored_address)
        return await self.async_step_user(user_input)

    async def _async_verify_conn(
        self, fingerprint: str, token: str, local_address: str | None
    ) -> VerifyResult:
        """Verify the connection credentials."""
        async with asyncio.timeout(VERIFY_TIMEOUT):
            return await create(
                fingerprint=fingerprint,
                access_token=token,
                client_session=async_get_clientsession(self.hass),
                local_address=local_address,
            ).verify()


class OnyxOptionsFlowHandler(OptionsFlowWithReload):
    """Handle an options flow for ONYX."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle options flow.

        user_input: submitted device and polling options"""
        errors: dict[str, str] = {}
        form_data = dict(self.config_entry.options)

        if user_input is not None:
            try:
                data = _normalize_options(user_input)
            except InvalidConfigurationException:
                errors[CONF_LOCAL_ADDRESS] = "invalid_local_address"
                form_data.update(user_input)
            else:
                return self.async_create_entry(title=self.config_entry.title, data=data)

        return self.async_show_form(
            step_id="init",
            data_schema=_get_options_schema(data=form_data),
            errors=errors,
        )


def _strip_value(value: object) -> str | None:
    """Return a non-empty stripped string, or None."""
    if not isinstance(value, str):
        return None
    return value.strip() or None


def _clamp(value: float, minimum: int, maximum: int) -> int:
    """Clamp value to the inclusive [minimum, maximum] integer range."""
    return min(maximum, max(minimum, round(value)))


def _normalize_options(user_input: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and clamp submitted options; raises InvalidConfigurationException."""
    local_address = normalize_local_address(user_input.get(CONF_LOCAL_ADDRESS))
    scan_interval = _clamp(
        user_input.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        MIN_SCAN_INTERVAL,
        MAX_SCAN_INTERVAL,
    )
    additional_delay = _clamp(
        user_input.get(CONF_ADDITIONAL_DELAY, DEFAULT_ADDITIONAL_DELAY),
        MIN_ADDITIONAL_DELAY,
        MAX_ADDITIONAL_DELAY,
    )
    interpolation_frequency = _clamp(
        user_input.get(CONF_INTERPOLATION_FREQUENCY, DEFAULT_INTERPOLATION_FREQUENCY),
        MIN_INTERPOLATION_FREQUENCY,
        MAX_INTERPOLATION_FREQUENCY,
    )
    closed_tolerance = _clamp(
        user_input.get(CONF_CLOSED_TOLERANCE, DEFAULT_CLOSED_TOLERANCE),
        MIN_CLOSED_TOLERANCE,
        MAX_CLOSED_TOLERANCE,
    )
    moving_timeout = _clamp(
        user_input.get(CONF_MOVING_TIMEOUT, DEFAULT_MOVING_TIMEOUT),
        MIN_MOVING_TIMEOUT,
        MAX_MOVING_TIMEOUT,
    )
    min_dim_duration = _clamp(
        user_input.get(CONF_MIN_DIM_DURATION, DEFAULT_MIN_DIM_DURATION),
        MIN_DIM_DURATION,
        MAX_DIM_DURATION,
    )
    max_dim_duration = _clamp(
        user_input.get(CONF_MAX_DIM_DURATION, DEFAULT_MAX_DIM_DURATION),
        MIN_DIM_DURATION,
        MAX_DIM_DURATION,
    )
    max_dim_duration = max(max_dim_duration, min_dim_duration)

    options: dict[str, Any] = {
        CONF_SCAN_INTERVAL: scan_interval,
        CONF_INTERPOLATION_FREQUENCY: interpolation_frequency,
        CONF_ADDITIONAL_DELAY: additional_delay,
        CONF_CLOSED_TOLERANCE: closed_tolerance,
        CONF_MOVING_TIMEOUT: moving_timeout,
        CONF_MIN_DIM_DURATION: min_dim_duration,
        CONF_MAX_DIM_DURATION: max_dim_duration,
    }
    _store_local_address(options, local_address)
    return options


def _store_local_address(options: dict[str, Any], local_address: str | None) -> None:
    """Store the local address, or remove it for the cloud API; never store None."""
    if local_address:
        options[CONF_LOCAL_ADDRESS] = local_address
    else:
        options.pop(CONF_LOCAL_ADDRESS, None)


def _get_options_schema(data: Mapping[str, Any] | None = None) -> vol.Schema:
    data = data if data is not None else {}
    return vol.Schema(
        {
            vol.Optional(
                CONF_LOCAL_ADDRESS,
                description={"suggested_value": data.get(CONF_LOCAL_ADDRESS)},
            ): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
            ),
            vol.Optional(
                CONF_INTERPOLATION_FREQUENCY,
                default=data.get(
                    CONF_INTERPOLATION_FREQUENCY, DEFAULT_INTERPOLATION_FREQUENCY
                ),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_INTERPOLATION_FREQUENCY,
                    max=MAX_INTERPOLATION_FREQUENCY,
                )
            ),
            vol.Optional(
                CONF_ADDITIONAL_DELAY,
                default=data.get(CONF_ADDITIONAL_DELAY, DEFAULT_ADDITIONAL_DELAY),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_ADDITIONAL_DELAY,
                    max=MAX_ADDITIONAL_DELAY,
                )
            ),
            vol.Optional(
                CONF_CLOSED_TOLERANCE,
                default=data.get(CONF_CLOSED_TOLERANCE, DEFAULT_CLOSED_TOLERANCE),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_CLOSED_TOLERANCE,
                    max=MAX_CLOSED_TOLERANCE,
                )
            ),
            vol.Optional(
                CONF_MOVING_TIMEOUT,
                default=data.get(CONF_MOVING_TIMEOUT, DEFAULT_MOVING_TIMEOUT),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_MOVING_TIMEOUT,
                    max=MAX_MOVING_TIMEOUT,
                )
            ),
            vol.Optional(
                CONF_MIN_DIM_DURATION,
                default=data.get(CONF_MIN_DIM_DURATION, DEFAULT_MIN_DIM_DURATION),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_DIM_DURATION,
                    max=MAX_DIM_DURATION,
                )
            ),
            vol.Optional(
                CONF_MAX_DIM_DURATION,
                default=data.get(CONF_MAX_DIM_DURATION, DEFAULT_MAX_DIM_DURATION),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_DIM_DURATION,
                    max=MAX_DIM_DURATION,
                )
            ),
            vol.Optional(
                CONF_SCAN_INTERVAL,
                default=data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_SCAN_INTERVAL,
                    max=MAX_SCAN_INTERVAL,
                )
            ),
        }
    )
