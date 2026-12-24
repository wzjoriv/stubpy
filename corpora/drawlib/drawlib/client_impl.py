"""A client in another module than the protocol it inherits (redis.client.Redis and redis.typing)."""
from __future__ import annotations

from functools import cached_property

from .client_protocols import CommandsProtocol, Dispatcher


class RemoteClient(CommandsProtocol):
    def __init__(self) -> None:
        self._event_dispatcher = Dispatcher()

    def execute(self, *args: object) -> object:
        return None


class LazyClient(CommandsProtocol):
    """Builds the protocol's private attribute on first use unless ``__init__`` was given one."""

    def __init__(self, dispatcher: Dispatcher | None = None) -> None:
        if dispatcher is not None:
            self._event_dispatcher = dispatcher

    @cached_property
    def _event_dispatcher(self) -> Dispatcher:
        return Dispatcher()

    def execute(self, *args: object) -> object:
        return None


class EchoCommands(CommandsProtocol):
    """A mixin in another module than its protocol."""

    def echo(self, text: str) -> object:
        return self.execute("ECHO", text)
