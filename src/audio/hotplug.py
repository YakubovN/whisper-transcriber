"""Hot-plug monitor: polls audio device lists and fires a callback on change."""
from __future__ import annotations

import threading
import time
from typing import Callable

from src.audio.devices import get_loopback_devices, get_microphone_devices


class DeviceMonitor:
    """Background thread that detects newly plugged/unplugged audio devices."""

    POLL_INTERVAL = 3.0  # seconds

    def __init__(self, on_change: Callable[[], None]) -> None:
        self._on_change = on_change
        self._running = False
        self._thread: threading.Thread | None = None
        self._last_mics: frozenset[str] = frozenset()
        self._last_sys: frozenset[str] = frozenset()

    def start(self) -> None:
        self._running = True
        # snapshot current state so first poll doesn't false-fire
        self._last_mics = _mic_names()
        self._last_sys = _sys_names()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False

    def _loop(self) -> None:
        while self._running:
            time.sleep(self.POLL_INTERVAL)
            try:
                mics = _mic_names()
                sys_devs = _sys_names()
                if mics != self._last_mics or sys_devs != self._last_sys:
                    self._last_mics = mics
                    self._last_sys = sys_devs
                    self._on_change()
            except Exception:
                pass


def _mic_names() -> frozenset[str]:
    try:
        return frozenset(d.name for d in get_microphone_devices())
    except Exception:
        return frozenset()


def _sys_names() -> frozenset[str]:
    try:
        return frozenset(d.name for d in get_loopback_devices())
    except Exception:
        return frozenset()
