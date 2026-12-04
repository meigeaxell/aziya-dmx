from __future__ import annotations

from abc import ABC, abstractmethod


class BaseDMXDriver(ABC):
    @abstractmethod
    def open(self) -> None: ...

    @abstractmethod
    def send(self, frame: bytes | bytearray) -> None: ...

    @abstractmethod
    def close(self) -> None: ...
