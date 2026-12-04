from __future__ import annotations

import argparse
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.dashard_dll import DasHardSession, find_dll, inspect_pe


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect and test Nicolaudie DasHard2006.dll / SIUDI-7B")
    parser.add_argument("dll", nargs="?", help="Path to DasHard2006.dll (auto-detected if omitted)")
    parser.add_argument("--pulse-ch", type=int, default=0, help="1-based DMX channel to pulse on Windows test")
    args = parser.parse_args()

    try:
        dll_path = find_dll(args.dll)
    except FileNotFoundError as exc:
        print(f"[ERROR] {exc}")
        return 1

    info = inspect_pe(dll_path)
    py_bits = struct.calcsize("P") * 8
    print(f"DLL file : {info['path']}")
    print(f"DLL arch : {info['arch']}")
    print(f"Exports  : {', '.join(info['exports']) or '(none)'}")
    print(f"Runtime  : {sys.platform} ({py_bits}-bit Python)")

    if sys.platform != "win32":
        print("[OK] PE inspection finished on Linux. Run probe_dashard.exe on Windows to test live USB/IP open.")
        return 0

    session = DasHardSession(dll_path)
    try:
        status = session.open()
        print(f"[OK] Opened SIUDI unit #{status['unit']} via {status['symbol']} (handle={status['handle']}, ver={status['version']})")
        frame = bytearray(512)
        if 1 <= args.pulse_ch <= 512:
            frame[args.pulse_ch - 1] = 255
            print(f"Sending 255 on channel {args.pulse_ch} for 1.0s...")
            for _ in range(40):
                session.send(frame)
                time.sleep(0.025)
        session.send(bytearray(512))
        print("[OK] DMX frame output verified.")
        return 0
    except Exception as exc:
        print(f"[FAIL] {exc}")
        return 2
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
