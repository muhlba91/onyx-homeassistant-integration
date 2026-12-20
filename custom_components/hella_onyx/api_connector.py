"""API connector for the ONYX integration."""

import asyncio
import logging
import random
import time
from contextlib import aclosing, suppress
from datetime import timedelta
from typing import Any

from aiohttp import ClientError, ClientResponseError, InvalidURL
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryError,
    HomeAssistantError,
)
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from onyx_client.client import OnyxClient, create
from onyx_client.data.automation import Automation
from onyx_client.data.device_command import DeviceCommand
from onyx_client.data.update_status import UpdateStatus
from onyx_client.device.device import Device
from onyx_client.enum.action import Action
from onyx_client.enum.verify_result import VerifyResult
from onyx_client.exception.invalid_configuration import InvalidConfigurationException
from onyx_client.stream.events import (
    AutomationsChanged,
    DeviceAdded,
    DeviceChanged,
    DeviceRemoved,
    Event,
    Resynced,
    Snapshot,
    UpdateChanged,
)
from onyx_client.utils.sanitize import describe_exception, protect

from .configuration import Configuration
from .const import (
    AUTOMATION_CONTEXT,
    AUTOMATION_TIMEOUT,
    COMMAND_RETRY_DELAY_MAX,
    COMMAND_RETRY_DELAY_MIN,
    COMMAND_TIMEOUT,
    DOMAIN,
    SNAPSHOT_TIMEOUT,
    STREAM_CHECK_INTERVAL,
    STREAM_RESTART_DELAY,
    STREAM_SILENCE_TIMEOUT,
    UPDATE_CONTEXT,
    UPDATE_INSTALL_REQUEST_TIMEOUT,
    VERIFY_TIMEOUT,
)
from .exceptions import CommandException

_LOGGER = protect(logging.getLogger(__name__))


class APIConnector(DataUpdateCoordinator):
    """API connector for an ONYX.CENTER.

    The state comes from the client's event stream. Every scan interval
    resyncs the stream, which replaces the state with a fresh snapshot. If
    the stream fails unexpectedly, the entities become unavailable and the
    stream restarts every STREAM_RESTART_DELAY until it succeeds. The client
    reconnects a dropped stream by itself; if no event, including the
    pulse, arrives for STREAM_SILENCE_TIMEOUT, the entities become
    unavailable until the next event."""

    def __init__(
        self,
        hass: HomeAssistant,
        config: Configuration,
        entry: ConfigEntry | None = None,
    ) -> None:
        """Initialize the connector.

        hass: the Home Assistant instance
        config: the integration configuration
        entry: the associated config entry, if any"""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=(
                timedelta(minutes=config.scan_interval)
                if config.scan_interval > 0
                else None
            ),
            request_refresh_debouncer=Debouncer(
                hass, _LOGGER, cooldown=0, immediate=True
            ),
        )
        self.config = config
        self.data: dict[str, Any] = {
            "devices": {},
            "automations": [],
            "update": None,
        }
        self._known_devices: set[str] | None = None
        self._known_automations: set[str] | None = None
        self._snapshot = asyncio.Event()
        self._stream_task: asyncio.Task | None = None
        self._stream_error: Exception | None = None
        self._restart_unsub = None
        self._restarting = False
        self._last_event: float | None = None
        self._check_unsub = None
        self._resync_requested = False
        self._silent = False
        # reconnects the integration did not request, e.g. a center restart
        self.stream_drops = 0
        self.center_device_id: str | None = None
        self._update_lock = asyncio.Lock()
        self.__client: OnyxClient | None = None

    def _client(self) -> OnyxClient:
        if self.__client is None:
            self.__client = create(
                fingerprint=self.config.fingerprint,
                access_token=self.config.token,
                client_session=async_get_clientsession(self.hass),
                local_address=self.config.local_address,
            )
        return self.__client

    @property
    def devices(self) -> dict[str, Device]:
        """Return all devices."""
        return self.data["devices"]

    @property
    def automations(self) -> list[Automation]:
        """Return all automations in the order of the ONYX App."""
        return self.data["automations"]

    def automation(self, identifier: str) -> Automation | None:
        """Get the automation with the provided identifier, if known.

        identifier: the automation identifier"""
        return next(
            (
                automation
                for automation in self.automations
                if automation.identifier == identifier
            ),
            None,
        )

    @property
    def update_status(self) -> UpdateStatus | None:
        """Return the software update status, if known."""
        return self.data["update"]

    def now(self) -> float:
        """Return the current time of the ONYX.CENTER as UNIX timestamp."""
        return self._client().now()

    async def _async_update_data(self) -> dict[str, Any]:
        """Start the event stream, or resync it if it is running."""
        # a restart and a scheduled refresh must not start two streams
        async with self._update_lock:
            if self._stream_task is not None and not self._stream_task.done():
                silent = self._stream_silent()
                # a resync during an outage merges into the pending reconnect
                self._resync_requested = not silent
                self._client().resync()
                if silent:
                    # keep the entities unavailable until the next snapshot
                    raise UpdateFailed("no events from the ONYX.CENTER")
                return self.data

            self._cancel_restart()
            try:
                await self._start_stream()
            except UpdateFailed:
                if self._restarting:
                    self._schedule_restart()
                raise
            self._restarting = False
            return self.data

    async def _start_stream(self) -> None:
        """Verify the connection and wait for the first snapshot of a new stream."""
        try:
            async with asyncio.timeout(VERIFY_TIMEOUT):
                result = await self._client().verify()
        except InvalidConfigurationException as ex:
            raise ConfigEntryError(f"invalid ONYX configuration: {ex}") from ex
        except (ClientError, TimeoutError, ValueError) as ex:
            raise UpdateFailed(describe_exception(ex)) from None
        if result == VerifyResult.UNAUTHORIZED:
            raise ConfigEntryAuthFailed("the access token was rejected")
        if result == VerifyResult.VERSION_UNSUPPORTED:
            raise ConfigEntryError(
                "the ONYX.CENTER does not support API v6, update its firmware"
            )
        if result != VerifyResult.OK:
            raise UpdateFailed("the ONYX.CENTER is unreachable")
        if self._shutdown_requested:
            raise UpdateFailed("the integration is shutting down")

        self._snapshot.clear()
        self._stream_error = None
        self._last_event = time.monotonic()
        self._resync_requested = False
        self._silent = False
        self._stream_task = self.hass.async_create_background_task(
            self._stream(), name=f"{DOMAIN}_stream"
        )
        snapshot_task = asyncio.create_task(self._snapshot.wait())
        try:
            async with asyncio.timeout(SNAPSHOT_TIMEOUT):
                await asyncio.wait(
                    {snapshot_task, self._stream_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )
        except asyncio.CancelledError:
            await self._stop_stream()
            raise
        except TimeoutError as ex:
            await self._stop_stream()
            raise UpdateFailed("no snapshot received") from ex
        finally:
            if not snapshot_task.done():
                snapshot_task.cancel()
                with suppress(asyncio.CancelledError):
                    await snapshot_task
        if not self._snapshot.is_set():
            error = self._stream_error
            await self._stop_stream()
            if isinstance(error, (ConfigEntryAuthFailed, UpdateFailed)):
                raise error
            if error is not None:
                raise UpdateFailed(describe_exception(error)) from None
            raise UpdateFailed("event stream stopped before snapshot")
        if self._check_unsub is None and not self._shutdown_requested:
            self._check_unsub = async_track_time_interval(
                self.hass,
                self._check_stream,
                timedelta(seconds=STREAM_CHECK_INTERVAL),
                name=f"{DOMAIN}_stream_check",
            )

    async def async_shutdown(self) -> None:
        """Stop the event stream when the config entry is unloaded."""
        await super().async_shutdown()
        await self._stop_stream()

    async def _stop_stream(self) -> None:
        """Stop the event stream and a pending restart."""
        # cancel the task and timers first, so failures while closing do not leak
        task, self._stream_task = self._stream_task, None
        if task is not None:
            task.cancel()
        self._cancel_restart()
        if self._check_unsub is not None:
            self._check_unsub()
            self._check_unsub = None
        if self.__client is not None:
            # a closed client cannot stream again
            await self.__client.close()
            self.__client = None
        if task is not None and task is not asyncio.current_task():
            await asyncio.wait({task})

    def device(self, uuid: str) -> Device | None:
        """Get the device associated with the provided UUID, if known.

        uuid: the device identifier"""
        return self.devices.get(uuid)

    async def send_device_command_action(self, uuid: str, action: Action) -> None:
        """Send an action command to a device.

        uuid: the device identifier
        action: the action to execute"""
        _LOGGER.info("executing %s for device %s", action.string(), uuid)
        await self._send_command(uuid, DeviceCommand(action=action))

    async def send_device_command_properties(
        self, uuid: str, properties: dict[str, Any]
    ) -> None:
        """Send property updates to a device.

        uuid: the device identifier
        properties: the target device properties"""
        _LOGGER.info("executing %s for device %s", properties, uuid)
        await self._send_command(uuid, DeviceCommand(properties=properties))

    async def _send_command(self, uuid: str, command: DeviceCommand) -> None:
        """Send the command, retrying once after a short randomized backoff.

        The ONYX.CENTER sometimes rejects or drops a burst of concurrent
        commands transiently. The client reports a failed response only as
        False, without its status code, so every rejected response is retried
        once, as are timeouts and connection errors. Each attempt is cut after
        COMMAND_TIMEOUT seconds, so a command takes about 21 seconds at most.
        The jitter keeps concurrent commands from retrying at the same instant.
        A malformed response (ValueError, including invalid JSON) and an invalid
        URL (aiohttp.InvalidURL, both a ClientError and a ValueError) are not
        retried and fail the command at once.

        A retry after a timeout can repeat a command the ONYX.CENTER already
        ran. That is harmless for open, close, stop, position, light on/off and
        brightness; it restarts a dim and makes a wink blink twice."""
        reason = None
        for attempt in (1, 2):
            log_reason = None
            timeout = asyncio.timeout(COMMAND_TIMEOUT)
            try:
                async with timeout:
                    sent = await self._client().send_command(uuid, command)
                if sent:
                    return
                reason = "rejected by the ONYX API"
                log_reason = f"{reason} (see the logged HTTP status)"
            except InvalidURL as ex:
                # also a ValueError: a bad URL is deterministic and not retried
                raise CommandException(
                    "ONYX_ACTION_ERROR", uuid, describe_exception(ex)
                ) from None
            except (ClientError, TimeoutError) as ex:
                # never the exception itself; the client logs rejected responses, raised
                # errors are logged only here
                if timeout.expired():
                    reason = f"timed out after {COMMAND_TIMEOUT} s"
                else:
                    reason = describe_exception(ex)
                log_reason = reason
            except ValueError as ex:
                # a malformed response will not get better by a retry
                raise CommandException(
                    "ONYX_ACTION_ERROR", uuid, describe_exception(ex)
                ) from None
            if attempt == 1:
                delay = random.uniform(COMMAND_RETRY_DELAY_MIN, COMMAND_RETRY_DELAY_MAX)
                _LOGGER.warning(
                    "command for device %s failed (%s), retrying in %.1f seconds",
                    uuid,
                    log_reason,
                    delay,
                )
                await asyncio.sleep(delay)
        raise CommandException("ONYX_ACTION_ERROR", uuid, reason) from None

    async def set_automation_enabled(self, identifier: str, enabled: bool) -> bool:
        """Enable or disable an automation; disabling cancels its commands.

        identifier: the automation identifier
        enabled: True to enable, False to disable"""
        _LOGGER.info(
            "%s automation %s", "enabling" if enabled else "disabling", identifier
        )
        client = self._client()
        switch = client.enable_automation if enabled else client.disable_automation
        try:
            async with asyncio.timeout(AUTOMATION_TIMEOUT):
                automation = await switch(identifier)
        except (ClientError, TimeoutError, ValueError) as ex:
            raise HomeAssistantError(
                f"failed to {'enable' if enabled else 'disable'} automation "
                f"{identifier}: {describe_exception(ex)}"
            ) from None
        if automation is None:
            return False
        # show the new state until the stream's AutomationsChanged replaces it
        self.data["automations"] = [
            automation if known.identifier == identifier else known
            for known in self.automations
        ]
        self._update_device_listeners(AUTOMATION_CONTEXT)
        return True

    async def install_update(self) -> bool:
        """Install the available software update, which restarts the ONYX.CENTER."""
        _LOGGER.info("installing the software update of the ONYX.CENTER")
        try:
            async with asyncio.timeout(UPDATE_INSTALL_REQUEST_TIMEOUT):
                return await self._client().install_update() is not None
        except (ClientError, TimeoutError, ValueError) as ex:
            raise HomeAssistantError(
                f"failed to install ONYX.CENTER update: {describe_exception(ex)}"
            ) from None

    async def _stream(self) -> None:
        """Consume the event stream until it is canceled or rejected."""
        try:
            async with aclosing(self._client().stream()) as events:
                async for event in events:
                    self._handle_event(event)
        except ClientResponseError as ex:
            if asyncio.current_task().cancelling():
                return  # stopped by _stop_stream while failing
            # the client raises only for rejected credentials (401/403)
            # never log the exception itself: its repr contains the request headers
            description = describe_exception(ex)
            _LOGGER.error("event stream rejected the credentials: %s", description)
            self._stream_error = ConfigEntryAuthFailed(description)
            if self._snapshot.is_set():
                self.async_set_update_error(UpdateFailed(description))
                if self.config_entry is not None:
                    self.config_entry.async_start_reauth(self.hass)
        except Exception as ex:
            if asyncio.current_task().cancelling():
                return  # stopped by _stop_stream while failing
            # the client reconnects by itself, so this is unexpected
            # no traceback for HTTP/connection errors: they may carry request data
            description = describe_exception(ex)
            update_error = (
                UpdateFailed(description) if isinstance(ex, ClientError) else ex
            )
            self._stream_error = update_error
            if self._snapshot.is_set():
                _LOGGER.error(
                    "event stream failed (%s), restarting in %s seconds",
                    description,
                    STREAM_RESTART_DELAY,
                    exc_info=not isinstance(ex, ClientError),
                )
                self.stream_drops += 1
                self.async_set_update_error(update_error)
                self._restarting = True
                self._schedule_restart()
            else:
                _LOGGER.error(
                    "event stream failed (%s)",
                    description,
                    exc_info=not isinstance(ex, ClientError),
                )

    def _schedule_restart(self) -> None:
        """Restart the event stream after STREAM_RESTART_DELAY."""
        self._cancel_restart()
        if self._shutdown_requested:
            return
        self._restart_unsub = async_call_later(
            self.hass, STREAM_RESTART_DELAY, self._handle_stream_restart
        )

    def _cancel_restart(self) -> None:
        """Cancel the pending restart, if any."""
        if self._restart_unsub is not None:
            self._restart_unsub()
            self._restart_unsub = None

    def _stream_silent(self) -> bool:
        """Return whether no event arrived for STREAM_SILENCE_TIMEOUT."""
        return (
            self._last_event is not None
            and time.monotonic() - self._last_event > STREAM_SILENCE_TIMEOUT
        )

    @callback
    def _check_stream(self, _now: Any) -> None:
        """Mark the entities unavailable while the running stream is silent."""
        if self._stream_task is None or self._stream_task.done():
            return  # a failed stream is handled by its restart
        if self.last_update_success and self._stream_silent():
            # one warning instead of the coordinator's error, e.g. during an update
            _LOGGER.warning(
                "no events from the ONYX.CENTER for %s seconds, "
                "entities are unavailable until it is back",
                STREAM_SILENCE_TIMEOUT,
            )
            self._silent = True
            self.last_update_success = False
            self.last_exception = UpdateFailed("no events from the ONYX.CENTER")
            self.async_update_listeners()

    @callback
    def _handle_stream_restart(self, _now: Any) -> None:
        """Restart the failed event stream with a refresh."""
        self._restart_unsub = None
        self.hass.async_create_background_task(
            self.async_request_refresh(), name=f"{DOMAIN}_stream_restart"
        )

    def _handle_event(self, event: Event) -> None:
        """Apply a stream event to the data and notify the affected entities."""
        _LOGGER.debug("received event %s", type(event).__name__)
        self._last_event = time.monotonic()
        recovered = self._silent and not isinstance(event, Resynced)
        if recovered:
            # the snapshot following Resynced brings the fresh state
            _LOGGER.info("events from the ONYX.CENTER are back")
            self._silent = False
            self.last_update_success = True
        if isinstance(event, Resynced):
            if self._resync_requested:
                self._resync_requested = False
            else:
                self.stream_drops += 1
        if isinstance(event, Snapshot):
            self.data = {
                "devices": dict(event.devices),
                "automations": event.automations,
                "update": event.update,
            }
            if self._known_devices is None:
                self._known_devices = set(event.devices)
            elif not set(event.devices) <= self._known_devices:
                self._reload("new devices in snapshot", set(event.devices))
            self._check_new_automations(event.automations)
            self._snapshot.set()
            self.async_update_listeners()
        elif isinstance(event, DeviceAdded):
            identifier = event.device.identifier
            self.devices[identifier] = event.device
            if identifier in (self._known_devices or ()):
                self._update_device_listeners(identifier)
            else:
                self._reload(f"device {identifier} added", {identifier})
        elif isinstance(event, DeviceChanged):
            self.devices[event.device.identifier] = event.device
            self._update_device_listeners(event.device.identifier)
        elif isinstance(event, DeviceRemoved):
            self.devices.pop(event.identifier, None)
            self._update_device_listeners(event.identifier)
        elif isinstance(event, AutomationsChanged):
            self.data["automations"] = event.automations
            self._check_new_automations(event.automations)
            self._update_device_listeners(AUTOMATION_CONTEXT)
        elif isinstance(event, UpdateChanged):
            self.data["update"] = event.update
            self._update_device_listeners(UPDATE_CONTEXT)
        if recovered and not isinstance(event, Snapshot):
            self.async_update_listeners()

    def _update_device_listeners(self, context: str) -> None:
        """Notify only the entities of the given device or other context."""
        for update_callback, listener_context in list(self._listeners.values()):
            if listener_context == context:
                update_callback()

    def _check_new_automations(self, automations: list[Automation]) -> None:
        """Reload the config entry once to add switches for new automations."""
        identifiers = {automation.identifier for automation in automations}
        if self._known_automations is None:
            self._known_automations = identifiers
        elif not identifiers <= self._known_automations:
            self._known_automations |= identifiers
            self._schedule_reload("new automations")

    def _reload(self, reason: str, devices: set[str]) -> None:
        """Reload the config entry once to add entities for the new devices."""
        self._known_devices = (self._known_devices or set()) | devices
        self._schedule_reload(reason)

    def _schedule_reload(self, reason: str) -> None:
        """Reload the config entry."""
        _LOGGER.info("reloading %s: %s", DOMAIN, reason)
        if self.config_entry is not None:
            self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)
