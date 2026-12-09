from __future__ import annotations

import ctypes
import os
import struct
import sys
from pathlib import Path

from core.drivers.base import BaseDMXDriver

DHDK_DASUSB = 1
DHDK_DASNET = 2
DHDK_DMXOUT = 1


def _candidate_dirs(explicit: Path | None) -> list[Path]:
    dirs: list[Path] = []
    if explicit is not None:
        dirs.append(explicit if explicit.is_dir() else explicit.parent)

    root = Path(__file__).resolve().parents[2]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        dirs.append(Path(meipass))
    if getattr(sys, "frozen", False):
        dirs.append(Path(sys.executable).resolve().parent)
    dirs.append(Path.cwd())
    dirs.append(root)

    if sys.platform == "win32":
        arch = "win64" if struct.calcsize("P") == 8 else "win32"
        dirs.append(root / "LsHardDevKit" / "LsHardDevKit" / "bin" / arch)
        dirs.append(root / "LsHardDevKit" / "bin" / arch)
    else:
        dirs.append(root / "LsHardDevKit" / "LsHardDevKit" / "bin" / "linux64")
        dirs.append(root / "LsHardDevKit" / "bin" / "linux64")
    return dirs


def _find_library(explicit: str | Path | None) -> tuple[Path, Path]:
    lib_name = "LsHardDevKit.dll" if sys.platform == "win32" else "libLsHardDevKit.so.1"
    exp_path = Path(explicit) if explicit else None
    if exp_path and exp_path.is_file():
        return exp_path, exp_path.parent

    for d in _candidate_dirs(exp_path):
        cand = d / lib_name
        if cand.is_file():
            return cand, d

    raise FileNotFoundError(
        f"{lib_name} не найден. Положи {lib_name} и napDb рядом с приложением или в LsHardDevKit/."
    )


def _find_napdb_dir(lib_dir: Path, explicit: str | Path | None) -> Path:
    exp_path = Path(explicit) if explicit else None
    candidates = [lib_dir, lib_dir.parent.parent / "assets", *_candidate_dirs(exp_path)]
    root = Path(__file__).resolve().parents[2]
    candidates.extend([
        root / "LsHardDevKit" / "LsHardDevKit" / "assets",
        root / "LsHardDevKit" / "assets",
    ])
    for d in candidates:
        if (d / "napDb").is_file():
            return d
    return lib_dir


class LsHardDriver(BaseDMXDriver):
    """Native Nicolaudie/LightingSoft USB-DMX driver via LsHardDevKit (Linux & Windows)."""

    def __init__(
        self,
        universe: int = 0,
        dll_path: str | Path | None = None,
        app_name: str = "DMXCanvas",
    ) -> None:
        self.universe = universe
        self.dll_path = dll_path
        self.app_name = app_name
        self._lib: ctypes.CDLL | None = None
        self._dev_handle: int = 0
        self._univ_handle: int = 0
        self.device_label: str = ""

    def _load_lib(self) -> tuple[ctypes.CDLL, Path]:
        lib_path, lib_dir = _find_library(self.dll_path)
        if sys.platform == "win32":
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(str(lib_dir))
            lib = ctypes.WinDLL(str(lib_path))
        else:
            # Fedora ships libcurl.so.4 while Ubuntu-built libLsHardDevKit.so.1 links libcurl-gnutls.so.4.
            gnutls_link = lib_dir / "libcurl-gnutls.so.4"
            if not gnutls_link.exists():
                for sys_curl in ("/usr/lib64/libcurl.so.4", "/usr/lib/x86_64-linux-gnu/libcurl.so.4"):
                    if Path(sys_curl).exists():
                        try:
                            gnutls_link.symlink_to(sys_curl)
                        except OSError:
                            pass
                        break
            if gnutls_link.exists():
                ctypes.CDLL(str(gnutls_link), mode=ctypes.RTLD_GLOBAL)
            lib = ctypes.CDLL(str(lib_path))

        lib.DHDK_init.argtypes = [ctypes.c_size_t, ctypes.c_char_p]
        lib.DHDK_deinit.argtypes = []
        lib.DHDK_enumerate.argtypes = []
        lib.DHDK_enumerate.restype = ctypes.c_bool
        lib.DHDK_getDeviceCount.argtypes = []
        lib.DHDK_getDeviceCount.restype = ctypes.c_size_t
        lib.DHDK_getDevice.argtypes = [ctypes.c_size_t]
        lib.DHDK_getDevice.restype = ctypes.c_size_t
        lib.DHDK_openDevice.argtypes = [ctypes.c_size_t]
        lib.DHDK_openDevice.restype = ctypes.c_bool
        lib.DHDK_closeDevice.argtypes = [ctypes.c_size_t]
        lib.DHDK_getDeviceTypeName.argtypes = [ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]
        lib.DHDK_getDeviceTypeName.restype = ctypes.c_bool
        lib.DHDK_getProductName.argtypes = [ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]
        lib.DHDK_getProductName.restype = ctypes.c_bool
        lib.DHDK_getDeviceSerial.argtypes = [ctypes.c_size_t]
        lib.DHDK_getDeviceSerial.restype = ctypes.c_size_t
        lib.DHDK_getDmxUniverseCount.argtypes = [ctypes.c_size_t]
        lib.DHDK_getDmxUniverseCount.restype = ctypes.c_size_t
        lib.DHDK_getDmxUniverse.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
        lib.DHDK_getDmxUniverse.restype = ctypes.c_size_t
        lib.DHDK_configureDmxUniverse.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
        lib.DHDK_configureDmxUniverse.restype = ctypes.c_bool
        lib.DHDK_sendDmx.argtypes = [ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]
        lib.DHDK_sendDmx.restype = ctypes.c_bool
        lib.DHDK_getLastError.argtypes = []
        lib.DHDK_getLastError.restype = ctypes.c_int
        return lib, lib_dir

    def open(self) -> None:
        lib, lib_dir = self._load_lib()
        prev_cwd = os.getcwd()
        napdb_dir = _find_napdb_dir(lib_dir, self.dll_path)
        try:
            # LsHardDevKit expects napDb in the working directory at init time.
            os.chdir(napdb_dir)
            lib.DHDK_init(DHDK_DASUSB, self.app_name.encode("utf-8"))
            if not lib.DHDK_enumerate():
                err = lib.DHDK_getLastError()
                lib.DHDK_deinit()
                raise RuntimeError(f"LsHardDevKit enumerate failed (err={err})")

            count = int(lib.DHDK_getDeviceCount())
            if count == 0:
                lib.DHDK_deinit()
                nap_hint = "" if (napdb_dir / "napDb").is_file() else " (файл napDb не найден рядом с LsHardDevKit.dll)"
                raise RuntimeError(f"USB-DMX интерфейс (SIUDI) не найден{nap_hint}.")

            dev = int(lib.DHDK_getDevice(0))
            tbuf = ctypes.create_string_buffer(128)
            pbuf = ctypes.create_string_buffer(128)
            lib.DHDK_getDeviceTypeName(dev, tbuf, 128)
            lib.DHDK_getProductName(dev, pbuf, 128)
            sn = int(lib.DHDK_getDeviceSerial(dev))
            label = f"{tbuf.value.decode(errors='replace')} ({pbuf.value.decode(errors='replace')} #{sn})"

            if not lib.DHDK_openDevice(dev):
                err = lib.DHDK_getLastError()
                lib.DHDK_deinit()
                hint = " — обнови прошивку в Hardware Manager" if err == 36 else ""
                raise RuntimeError(f"Не удалось открыть {label} (err={err}{hint})")

            ucount = int(lib.DHDK_getDmxUniverseCount(dev))
            if self.universe >= ucount:
                lib.DHDK_closeDevice(dev)
                lib.DHDK_deinit()
                raise RuntimeError(f"Universe {self.universe} недоступен (всего {ucount}).")

            univ = int(lib.DHDK_getDmxUniverse(dev, self.universe))
            if not lib.DHDK_configureDmxUniverse(univ, DHDK_DMXOUT):
                err = lib.DHDK_getLastError()
                lib.DHDK_closeDevice(dev)
                lib.DHDK_deinit()
                raise RuntimeError(f"Не удалось настроить DMX OUT (err={err})")

            self._lib = lib
            self._dev_handle = dev
            self._univ_handle = univ
            self.device_label = label
        finally:
            os.chdir(prev_cwd)

    def send(self, frame: bytes | bytearray) -> None:
        if self._lib is None or not self._univ_handle:
            return
        if len(frame) != 512:
            buf = bytes(frame[:512]).ljust(512, b"\x00")
        else:
            buf = bytes(frame)
        self._lib.DHDK_sendDmx(self._univ_handle, buf, 512)

    def close(self) -> None:
        if self._lib is not None:
            try:
                if self._dev_handle:
                    self._lib.DHDK_closeDevice(self._dev_handle)
            finally:
                try:
                    self._lib.DHDK_deinit()
                finally:
                    self._lib = None
                    self._dev_handle = 0
                    self._univ_handle = 0
