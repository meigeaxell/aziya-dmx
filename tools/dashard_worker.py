from __future__ import annotations

import argparse
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.dashard_dll import DasHardSession, find_dll


def main() -> int:
    parser = argparse.ArgumentParser(description="32-bit UDP -> DasHard2006.dll bridge worker")
    parser.add_argument("--dll", default=None, help="Path to DasHard2006.dll")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9990)
    args = parser.parse_args()

    session = DasHardSession(find_dll(args.dll))
    session.open()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((args.host, args.port))
    try:
        while True:
            data, addr = sock.recvfrom(1024)
            if data == b"PING":
                sock.sendto(b"PONG", addr)
            elif data == b"QUIT":
                break
            elif data.startswith(b"Art-Net\x00") and len(data) >= 20:
                session.send(data[18 : 18 + 512])
            elif len(data) <= 512:
                session.send(data)
    finally:
        sock.close()
        session.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
