from __future__ import annotations

from collections.abc import Callable

from core.drivers.base import BaseDMXDriver


class MockDriver(BaseDMXDriver):
    def __init__(self, on_frame: Callable[[bytes], None] | None = None) -> None:
        self.last_frame = bytearray(512)
        self.frames_sent = 0
        self.is_open = False
        self._on_frame = on_frame

    def open(self) -> None:
        self.is_open = True

    def send(self, frame: bytes | bytearray) -> None:
        if not self.is_open:
            raise RuntimeError("MockDriver is not open")
        self.last_frame[:] = bytes(frame[:512]).ljust(512, b"\x00")
        self.frames_sent += 1
        if self._on_frame is not None:
            self._on_frame(bytes(self.last_frame))

    def close(self) -> None:
        self.is_open = False
