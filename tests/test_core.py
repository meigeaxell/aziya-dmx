from __future__ import annotations

import socket
import struct
import tempfile
import time
import unittest
from pathlib import Path

from core.dmx_engine import DMXEngine
from core.drivers.artnet_driver import ArtNetDriver
from core.drivers.mock_driver import MockDriver
from models.fixture import U16_MAX, Fixture, FixtureProfile
from tools.dashard_dll import inspect_pe

PROFILE_PATH = Path(__file__).resolve().parent.parent / "config/profiles/generic_beam_16ch.json"


class CoreEngineTests(unittest.TestCase):
    def test_fixture_16bit_inversion_and_safety_limits(self) -> None:
        profile = FixtureProfile.from_json(PROFILE_PATH)
        fx = Fixture(
            id="h1",
            name="Head 1",
            profile=profile,
            start_address=11,
            invert_pan=True,
            pan_min=1000,
            pan_max=60000,
            tilt_min=2000,
            tilt_max=50000,
        )
        fx.dimmer = 200
        fx.set_color_name("red")
        fx.set_aim_u16(pan=65000, tilt=55000, snap=True)

        buf = bytearray(512)
        fx.write_dmx(buf, master_dimmer=0.5, blackout=False)

        # Inverted pan: 65535 - 65000 = 535 -> clamped up to pan_min=1000 (0x03E8)
        self.assertEqual(buf[10], 1000 >> 8)
        self.assertEqual(buf[11], 1000 & 0xFF)
        # Tilt clamped down to tilt_max=50000 (0xC350)
        self.assertEqual(buf[12], 50000 >> 8)
        self.assertEqual(buf[13], 50000 & 0xFF)
        # Dimmer 200 * 0.5 = 100, shutter auto-opened to 255, color red = 15
        self.assertEqual(buf[15], 100)
        self.assertEqual(buf[16], 255)
        self.assertEqual(buf[17], 15)

        fx.write_dmx(buf, master_dimmer=1.0, blackout=True)
        self.assertEqual(buf[15], 0)
        self.assertEqual(buf[16], 0)

    def test_artnet_packet_and_udp_loopback(self) -> None:
        rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rx.bind(("127.0.0.1", 0))
        rx.settimeout(1.0)
        port = rx.getsockname()[1]

        drv = ArtNetDriver(host="127.0.0.1", port=port, universe=2)
        drv.open()
        try:
            frame = bytearray(512)
            frame[0] = 123
            frame[511] = 231
            drv.send(frame)
            pkt, _ = rx.recvfrom(1024)
        finally:
            drv.close()
            rx.close()

        self.assertEqual(len(pkt), 18 + 512)
        self.assertEqual(pkt[:8], b"Art-Net\x00")
        self.assertEqual(struct.unpack_from("<H", pkt, 8)[0], 0x5000)
        self.assertEqual(struct.unpack_from(">H", pkt, 10)[0], 14)
        self.assertEqual(struct.unpack_from("<H", pkt, 14)[0], 2)
        self.assertEqual(struct.unpack_from(">H", pkt, 16)[0], 512)
        self.assertEqual(pkt[18], 123)
        self.assertEqual(pkt[18 + 511], 231)

    def test_engine_ema_smoothing_and_40hz_loop(self) -> None:
        mock = MockDriver()
        engine = DMXEngine(driver=mock, fps=100.0, smoothing=0.5)
        profile = FixtureProfile.from_json(PROFILE_PATH)
        fx = Fixture("h1", "Head 1", profile, start_address=1)
        fx.set_aim_u16(0, U16_MAX, snap=True)
        fx.set_aim_u16(40000, 10000, snap=False)
        engine.add_fixture(fx)

        mock.open()
        engine.tick()
        # After 1 tick with alpha=0.5: 0 -> 20000
        self.assertAlmostEqual(fx.current_pan, 20000.0)
        mock.close()

        engine.start()
        time.sleep(0.06)
        engine.stop()
        self.assertGreaterEqual(mock.frames_sent, 4)

    def test_pe_header_x86_detection(self) -> None:
        pe = bytearray(512)
        pe[:2] = b"MZ"
        struct.pack_into("<I", pe, 0x3C, 0x80)
        pe[0x80:0x84] = b"PE\x00\x00"
        struct.pack_into("<HHIIIHH", pe, 0x84, 0x014C, 0, 0, 0, 0, 224, 0x2102)
        struct.pack_into("<H", pe, 0x98, 0x10B)

        with tempfile.TemporaryDirectory() as tmpdir:
            dll_path = Path(tmpdir) / "fake_dashard.dll"
            dll_path.write_bytes(pe)
            info = inspect_pe(dll_path)
        self.assertEqual(info["bits"], 32)
        self.assertEqual(info["arch"], "x86 (32-bit)")


if __name__ == "__main__":
    unittest.main()
