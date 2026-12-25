"""The secondary host backend."""
import enum


class Channel(enum.IntEnum):
    LOW = 1
    HIGH = 2


CHANNEL = Channel.LOW
