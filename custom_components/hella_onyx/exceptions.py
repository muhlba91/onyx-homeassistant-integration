"""Exceptions for the ONYX integration."""

import logging

from homeassistant.exceptions import HomeAssistantError
from onyx_client.utils.sanitize import protect

_LOGGER = protect(logging.getLogger(__name__))


class CommandException(HomeAssistantError):
    """Exception for a failed command.

    A HomeAssistantError, so that automations can continue on error."""

    def __init__(self, msg: str, uuid: str, reason: str | None = None) -> None:
        """Initialize the command exception.

        msg: the error code or summary
        uuid: the identifier of the target device
        reason: the token-free failure reason"""
        super().__init__(f"{msg}: {reason}" if reason else msg)
        self.uuid = uuid
        # the single error log of a failed command; the reason is token-free
        _LOGGER.error("command errored: %s for id %s (%s)", msg, uuid, reason)
