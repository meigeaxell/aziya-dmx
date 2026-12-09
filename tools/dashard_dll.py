from __future__ import annotations

import ctypes
import struct
import sys
from pathlib import Path

# DasHard2006.dll (DasUsbCommand) command IDs
USB_INIT = 1
USB_EXIT = 2
USB_OPEN = 3
USB_CLOSE = 4
USB_DMXOUTOFF = 5
USB_DMXOUT = 6

# Legacy DasHard.dll (DasHardCommand) command IDs
DHC_OPEN = 1
DHC_CLOSE = 2
DHC_DMXOUTOFF = 3
DHC_DMXOUT = 4
DHC_VERSION = 9
DHC_INIT = 33
DHC_EXIT = 34

CANDIDATE_DLLS = ("DasHard2006.dll", "_DasHard2006.dll", "DasHard.dll")
ENTRY_SYMBOLS = ("DasUsbCommand", "DasHardCommand", "HardDllCommand")


def inspect_pe(path: str | Path) -> dict[str, object]:
    data = Path(path).read_bytes()
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise ValueError(f"{path}: not a valid PE/DLL file")
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    if pe_off + 24 > len(data) or data[pe_off : pe_off + 4] != b"PE\x00\x00":
        raise ValueError(f"{path}: missing PE signature")

    machine, num_sections, _, _, _, opt_size, _ = struct.unpack_from("<HHIIIHH", data, pe_off + 4)
    arch = {0x014C: "x86 (32-bit)", 0x8664: "x64 (64-bit)"}.get(machine, f"unknown (0x{machine:04x})")
    bits = {0x014C: 32, 0x8664: 64}.get(machine, 0)

    opt_off = pe_off + 24
    pe_magic = struct.unpack_from("<H", data, opt_off)[0]
    dd_off = opt_off + (112 if pe_magic == 0x20B else 96)
    export_rva, _ = struct.unpack_from("<II", data, dd_off)

    sec_off = opt_off + opt_size
    sections = []
    for i in range(num_sections):
        _, virt_size, virt_addr, raw_size, raw_ptr = struct.unpack_from("<8sIIII", data, sec_off + i * 40)
        sections.append((virt_addr, max(virt_size, raw_size), raw_ptr))

    def rva_to_off(rva: int) -> int | None:
        for va, size, ptr in sections:
            if va <= rva < va + size:
                off = ptr + (rva - va)
                return off if off < len(data) else None
        return None

    exports: list[str] = []
    if export_rva:
        exp_off = rva_to_off(export_rva)
        if exp_off is not None and exp_off + 40 <= len(data):
            num_names, _, names_rva = struct.unpack_from("<III", data, exp_off + 24)
            names_off = rva_to_off(names_rva)
            if names_off is not None:
                for i in range(min(num_names, 256)):
                    name_rva = struct.unpack_from("<I", data, names_off + i * 4)[0]
                    n_off = rva_to_off(name_rva)
                    if n_off is not None:
                        end = data.find(b"\x00", n_off)
                        if end != -1:
                            exports.append(data[n_off:end].decode("ascii", errors="replace"))

    return {"path": str(path), "arch": arch, "bits": bits, "exports": exports}


def find_dll(explicit: str | Path | None = None, search_dir: str | Path | None = None) -> Path:
    if explicit:
        p = Path(explicit)
        if p.is_file():
            return p
        raise FileNotFoundError(f"DLL not found: {p}")
    roots = [Path(search_dir)] if search_dir else []
    if getattr(sys, "frozen", False):
        roots.append(Path(sys.executable).resolve().parent)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass))
    roots.extend([Path.cwd(), Path(__file__).resolve().parent.parent])
    for root in roots:
        for name in CANDIDATE_DLLS:
            candidate = root / name
            if candidate.is_file():
                return candidate
    raise FileNotFoundError(f"None of {CANDIDATE_DLLS} found in {[str(r) for r in roots]}")


class DasHardSession:
    def __init__(self, dll_path: str | Path) -> None:
        self.dll_path = Path(dll_path)
        self._cmd = None
        self._offset = 0
        self._opened = False
        self._buf = (ctypes.c_ubyte * 512)()

    def open(self) -> dict[str, int | str]:
        if sys.platform != "win32":
            raise RuntimeError("Direct DLL loading requires Windows (use probe_dashard.py to inspect PE on Linux)")
        info = inspect_pe(self.dll_path)
        py_bits = struct.calcsize("P") * 8
        if info["bits"] and info["bits"] != py_bits:
            raise OSError(193, f"Python is {py_bits}-bit, but {self.dll_path.name} is {info['arch']}")

        lib = ctypes.CDLL(str(self.dll_path))
        symbol_name = next((s for s in ENTRY_SYMBOLS if hasattr(lib, s)), None)
        if not symbol_name:
            raise AttributeError(f"{self.dll_path.name} exports {info['exports']}, expected one of {ENTRY_SYMBOLS}")

        fn = getattr(lib, symbol_name)
        fn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_ubyte)]
        fn.restype = ctypes.c_int
        self._cmd = fn
        self._use_2006 = symbol_name == "DasUsbCommand"

        c_init = USB_INIT if self._use_2006 else DHC_INIT
        c_open = USB_OPEN if self._use_2006 else DHC_OPEN
        c_exit = USB_EXIT if self._use_2006 else DHC_EXIT

        init_rc = fn(c_init, 0, None)
        version = fn(DHC_VERSION, 0, None) if not self._use_2006 else init_rc

        for idx in range(10):
            offset = idx * 100
            rc = fn(offset + c_open, 0, None)
            if rc > 0:
                self._offset = offset
                self._opened = True
                return {"symbol": symbol_name, "init_rc": init_rc, "version": version, "handle": rc, "unit": idx}

        fn(c_exit, 0, None)
        raise RuntimeError(
            f"{self.dll_path.name} loaded ({symbol_name}, init={init_rc}), but DHC_OPEN returned <= 0. "
            "Check that SIUDI-7B is plugged in, DLL supports SIUDI-7B (2016+), and SunliteSuite2.exe is closed."
        )

    def send(self, frame: bytes | bytearray) -> int:
        if not self._opened or self._cmd is None:
            raise RuntimeError("DasHardSession is not open")
        ctypes.memmove(self._buf, bytes(frame[:512]).ljust(512, b"\x00"), 512)
        c_out = USB_DMXOUT if getattr(self, "_use_2006", False) else DHC_DMXOUT
        return int(self._cmd(self._offset + c_out, 512, self._buf))

    def close(self) -> None:
        if self._cmd is not None:
            c_off = USB_DMXOUTOFF if getattr(self, "_use_2006", False) else DHC_DMXOUTOFF
            c_close = USB_CLOSE if getattr(self, "_use_2006", False) else DHC_CLOSE
            c_exit = USB_EXIT if getattr(self, "_use_2006", False) else DHC_EXIT
            if self._opened:
                self._cmd(self._offset + c_off, 0, None)
                self._cmd(self._offset + c_close, 0, None)
                self._opened = False
            self._cmd(c_exit, 0, None)
            self._cmd = None
