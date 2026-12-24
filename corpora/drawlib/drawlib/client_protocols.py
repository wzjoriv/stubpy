"""Protocols told apart only by a private marker, as redis.typing's sync and async client protocols."""
from __future__ import annotations

from collections.abc import Awaitable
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
