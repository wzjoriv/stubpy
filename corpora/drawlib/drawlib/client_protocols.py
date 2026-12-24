"""Protocols told apart only by a private marker, as redis.typing's sync and async client protocols."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Literal, Protocol, overload, runtime_checkable


@runtime_checkable
class SyncClient(Protocol):
    _is_async_client: Literal[False]


class AsyncClient(Protocol):
    _is_async_client: Literal[True]

    def _send(self, payload: bytes) -> None: ...


class Dispatcher:
    """Delivers client events."""


class CommandsProtocol(Protocol):
    _event_dispatcher: Dispatcher

    def execute(self, *args: object) -> object: ...


class LocalClient(CommandsProtocol):
    """Assigns the protocol's private attribute only in ``__init__`` (redis's clients)."""

    def __init__(self) -> None:
        self._event_dispatcher = Dispatcher()

    def execute(self, *args: object) -> object:
        return None


class Commands:
    @overload
    def ping(self: SyncClient) -> bool: ...
    @overload
    def ping(self: AsyncClient) -> Awaitable[bool]: ...
    def ping(self) -> bool | Awaitable[bool]:
        """``bool`` from a sync client, an awaitable from an async one."""
        return True


class FlushCommands(CommandsProtocol):
    """A mixin that leaves the protocol's attribute to the client it is mixed into (redis's ACLCommands)."""

    def flush(self) -> object:
        return self.execute("FLUSH")


class FlushingClient(FlushCommands, LocalClient):
    """Gets the attribute from LocalClient, so it is concrete."""


AsyncFlushCommands = FlushCommands


class TrimCommands(AsyncFlushCommands):
    """Inherits the protocol through a class alias (redis's ``AsyncHyperlogCommands = HyperlogCommands``)."""

    def trim(self) -> object:
        return self.execute("TRIM")


class PushParser(Protocol):
    """A protocol attribute with a default is implemented, not abstract (redis's PushNotificationsParser)."""

    push_handler: Callable[[bytes], object] | None = None

    def on_push(self, message: bytes) -> object: ...


class ReplyParser(PushParser):
    """Takes the protocol's default, so it is concrete (redis's _RESP3Parser)."""

    def on_push(self, message: bytes) -> object:
        return self.push_handler(message) if self.push_handler else None
