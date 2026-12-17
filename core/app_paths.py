from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_DIR_NAME = "DMXCanvas"


def bundle_root() -> Path:
    """Root directory containing bundled read-only resources (or repo root in dev)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass).resolve()
    return Path(__file__).resolve().parent.parent


def resource_path(rel: str) -> Path:
    return bundle_root() / rel


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def user_config_dir(override: Path | None = None) -> Path:
    """Persistent user config directory that survives app reinstalls/updates.

    In dev mode (running from source), defaults to repo ``config/`` so git workflows
    keep working as expected. In frozen builds (Windows/Linux binaries), uses
    ``%APPDATA%/DMXCanvas`` on Windows or ``~/.config/dmxcanvas`` on Linux.
    """
    if override is not None:
        return override.resolve()
    if not is_frozen():
        return (bundle_root() / "config").resolve()
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
        return (base / APP_DIR_NAME).resolve()
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else (Path.home() / ".config")
    return (base / APP_DIR_NAME.lower()).resolve()


def ensure_user_config_seeded(
    target_dir: Path | None = None,
    bundled_config_dir: Path | None = None,
) -> Path:
    """Create persistent config dir and copy missing default files once.

    Existing user files (calibrations, show cues, hotkeys, custom profiles) are
    NEVER overwritten on subsequent updates.
    """
    dst = (target_dir or user_config_dir()).resolve()
    src = (bundled_config_dir or resource_path("config")).resolve()
    dst.mkdir(parents=True, exist_ok=True)
    if dst == src or not src.is_dir():
        return dst

    for fname in ("venue.json", "show.json", "hotkeys.json", "audio.json"):
        src_file = src / fname
        dst_file = dst / fname
        if src_file.is_file() and not dst_file.exists():
            shutil.copy2(src_file, dst_file)

    src_profiles = src / "profiles"
    dst_profiles = dst / "profiles"
    if src_profiles.is_dir():
        dst_profiles.mkdir(parents=True, exist_ok=True)
        for prof in src_profiles.glob("*.json"):
            dst_prof = dst_profiles / prof.name
            if not dst_prof.exists():
                shutil.copy2(prof, dst_prof)

    return dst
