from __future__ import annotations

import threading
import time

from core.drivers.base import BaseDMXDriver
from models.fixture import Fixture


class DMXEngine:
    def __init__(
        self,
        driver: BaseDMXDriver,
        fps: float = 40.0,
        smoothing: float = 0.42,
    ) -> None:
        self.driver = driver
        self.fps = fps
        self.smoothing = smoothing
        self.master_dimmer = 1.0
        self.blackout = False

        self._fixtures: dict[str, Fixture] = {}
        self._universe = bytearray(512)
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_tick_t: float | None = None

    def add_fixture(self, fixture: Fixture) -> None:
        with self._lock:
            self._fixtures[fixture.id] = fixture

    def remove_fixture(self, fixture_id: str) -> None:
        with self._lock:
            self._fixtures.pop(fixture_id, None)

    def fixtures(self, group: str | None = None) -> list[Fixture]:
        with self._lock:
            items = list(self._fixtures.values())
        if group is None or group == "all":
            return items
        return [f for f in items if f.group == group]

    def set_blackout(self, active: bool) -> None:
        with self._lock:
            self.blackout = bool(active)

    def trigger_lamp(self, action: str, fixture_ids: set[str] | None = None, now: float | None = None) -> int:
        t_now = time.monotonic() if now is None else now
        count = 0
        with self._lock:
            for fx in self._fixtures.values():
                if fixture_ids is not None and fx.id not in fixture_ids:
                    continue
                if fx.trigger_lamp(action, now=t_now):
                    count += 1
        return count

    def swap_driver(self, new_driver: BaseDMXDriver) -> None:
        new_driver.open()
        with self._lock:
            old = self.driver
            self.driver = new_driver
        try:
            old.close()
        except Exception:
            pass

    def snapshot(self) -> bytes:
        with self._lock:
            return bytes(self._universe)

    def _effective_alpha(self, t_now: float) -> float:
        s = self.smoothing
        if s >= 1.0:
            self._last_tick_t = t_now
            return 1.0
        if s <= 0.0:
            self._last_tick_t = t_now
            return 0.0
        prev = self._last_tick_t
        self._last_tick_t = t_now
        if prev is None or t_now <= prev:
            return s
        dt = min(0.25, max(0.002, t_now - prev))
        return 1.0 - ((1.0 - s) ** (dt * self.fps))

    def tick(self, now: float | None = None) -> bytes:
        t_now = time.monotonic() if now is None else now
        with self._lock:
            alpha = self._effective_alpha(t_now)
            self._universe[:] = b"\x00" * 512
            for fx in self._fixtures.values():
                fx.step_smoothing(alpha, now=t_now)
                fx.write_dmx(self._universe, master_dimmer=self.master_dimmer, blackout=self.blackout, now=t_now)
            frame = bytes(self._universe)
            drv = self.driver
        drv.send(frame)
        return frame

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self.driver.open()
        self._stop.clear()
        self._last_tick_t = None
        self._thread = threading.Thread(target=self._run_loop, name="dmx-40hz", daemon=True)
        self._thread.start()

    def _run_loop(self) -> None:
        period = 1.0 / self.fps
        next_t = time.monotonic()
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception as exc:
                print(f"[WARN] DMXEngine tick error: {exc}")
            next_t += period
            sleep_for = next_t - time.monotonic()
            if sleep_for > 0:
                self._stop.wait(sleep_for)
            else:
                next_t = time.monotonic()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        try:
            self.driver.send(b"\x00" * 512)
        except Exception:
            pass
        self.driver.close()
