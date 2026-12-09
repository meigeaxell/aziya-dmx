from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

from core.drivers.base import BaseDMXDriver
from tools.dashard_dll import DasHardSession, find_dll


class DasHardDriver(BaseDMXDriver):
    def __init__(self, dll_path: str | Path | None = None, worker_port: int = 9990) -> None:
        self._dll_path = dll_path
        self._worker_port = worker_port
        self._session: DasHardSession | None = None
        self._proc: subprocess.Popen[bytes] | None = None
        self._sock: socket.socket | None = None

    def open(self) -> None:
        dll = find_dll(self._dll_path)
        session = DasHardSession(dll)
        try:
            session.open()
            self._session = session
            return
        except OSError as exc:
            if exc.errno != 193 and getattr(exc, "winerror", None) != 193:
                raise

        worker_exe = self._find_worker_exe(dll.parent)
        self._proc = subprocess.Popen(
            [str(worker_exe), "--dll", str(dll), "--port", str(self._worker_port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.25)
        deadline = time.monotonic() + 8.0
        ready = False
        try:
            while time.monotonic() < deadline:
                if self._proc.poll() is not None:
                    err_txt = ""
                    if self._proc.stderr is not None:
                        err_txt = self._proc.stderr.read().decode("utf-8", errors="replace").strip()
                    raise RuntimeError(f"32-bit dashard_worker exited ({self._proc.returncode}): {err_txt}")
                try:
                    sock.sendto(b"PING", ("127.0.0.1", self._worker_port))
                    reply, _ = sock.recvfrom(64)
                    if reply == b"PONG":
                        ready = True
                        break
                except OSError:
                    time.sleep(0.15)
            if not ready:
                raise RuntimeError("32-bit dashard_worker handshake timeout (8s)")
        except Exception as exc:
            sock.close()
            self.close()
            raise RuntimeError(f"32-bit dashard_worker failed to initialize SIUDI interface: {exc}") from exc
        sock.settimeout(None)
        self._sock = sock

    @staticmethod
    def _find_worker_exe(dll_dir: Path) -> Path:
        exe_dir = Path(sys.executable).resolve().parent
        for root in (exe_dir, dll_dir, Path.cwd(), Path(__file__).resolve().parents[2] / "dist"):
            candidate = root / "dashard_worker.exe"
            if candidate.is_file():
                return candidate
        raise FileNotFoundError("32-bit dashard_worker.exe not found next to executable or DLL")

    def send(self, frame: bytes | bytearray) -> None:
        payload = bytes(frame[:512]).ljust(512, b"\x00")
        if self._session is not None:
            self._session.send(payload)
        elif self._sock is not None:
            self._sock.sendto(payload, ("127.0.0.1", self._worker_port))
        else:
            raise RuntimeError("DasHardDriver is not open")

    def close(self) -> None:
        if self._session is not None:
            self._session.close()
            self._session = None
        if self._sock is not None:
            try:
                self._sock.sendto(b"QUIT", ("127.0.0.1", self._worker_port))
            except OSError:
                pass
            self._sock.close()
            self._sock = None
        if self._proc is not None:
            try:
                self._proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None
