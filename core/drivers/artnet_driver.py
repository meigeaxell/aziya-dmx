from __future__ import annotations

import socket
import struct

from core.drivers.base import BaseDMXDriver


class ArtNetDriver(BaseDMXDriver):
    def __init__(self, host: str = "127.0.0.1", port: int = 6454, universe: int = 0) -> None:
        self.host = host
        self.port = port
        self.universe = universe
        self._seq = 1
        self._sock: socket.socket | None = None

    @staticmethod
    def build_packet(frame: bytes | bytearray, universe: int = 0, seq: int = 1) -> bytes:
        payload = bytes(frame[:512]).ljust(512, b"\x00")
        header = (
            b"Art-Net\x00"
            + struct.pack("<H", 0x5000)       # OpDmx (little-endian)
            + struct.pack(">H", 14)           # ProtVer 14 (big-endian)
            + struct.pack("BB", seq & 0xFF, 0)
            + struct.pack("<H", universe & 0x7FFF)
            + struct.pack(">H", 512)          # Length 512 (big-endian)
        )
        return header + payload

    def open(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            if self.host.endswith(".255") or self.host == "255.255.255.255":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        except Exception:
            sock.close()
            raise
        self._sock = sock

    def send(self, frame: bytes | bytearray) -> None:
        if self._sock is None:
            raise RuntimeError("ArtNetDriver is not open")
        pkt = self.build_packet(frame, self.universe, self._seq)
        self._seq = 1 if self._seq >= 255 else self._seq + 1
        self._sock.sendto(pkt, (self.host, self.port))

    def close(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None
