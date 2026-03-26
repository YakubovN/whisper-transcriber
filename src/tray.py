"""System tray icon via pystray + Pillow."""
from __future__ import annotations

import threading
from typing import Callable, Optional

from PIL import Image, ImageDraw  # type: ignore


def _make_icon() -> Image.Image:
    """Generate a simple mic-like icon programmatically."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # dark background circle
    draw.ellipse([2, 2, size - 2, size - 2], fill=(30, 30, 30, 255))
    # white mic body
    draw.rounded_rectangle([22, 10, 42, 36], radius=10, fill=(255, 255, 255, 255))
    # mic stand arc
    draw.arc([14, 24, 50, 50], start=0, end=180, fill=(255, 255, 255, 255), width=3)
    # stand line
    draw.line([32, 50, 32, 56], fill=(255, 255, 255, 255), width=3)
    draw.line([24, 56, 40, 56], fill=(255, 255, 255, 255), width=3)
    return img


def _load_icon() -> Image.Image:
    import os
    icon_path = os.path.join(os.path.dirname(__file__), "..", "assets", "icon.png")
    if os.path.exists(icon_path):
        return Image.open(icon_path).convert("RGBA")
    return _make_icon()


class TrayApp:
    def __init__(
        self,
        on_start: Callable[[], None],
        on_pause: Callable[[], None],
        on_stop: Callable[[], None],
        on_settings: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self._on_start = on_start
        self._on_pause = on_pause
        self._on_stop = on_stop
        self._on_settings = on_settings
        self._on_quit = on_quit
        self._icon = None
        self._state = "stopped"  # stopped / recording / paused

    def run(self) -> None:
        """Blocking – call from the main thread."""
        import pystray  # type: ignore

        self._pystray = pystray
        icon_image = _load_icon()
        self._icon = pystray.Icon(
            "Транскрибатор",
            icon_image,
            "Транскрибатор",
            menu=self._build_menu(),
        )
        # double-click opens settings
        self._icon.on_double_click = lambda *_: self._on_settings()
        self._icon.run()

    def _build_menu(self):
        pystray = self._pystray
        return pystray.Menu(
            pystray.MenuItem(
                "▶ Старт",
                lambda *_: self._action_start(),
                default=False,
                enabled=lambda item: self._state == "stopped",
            ),
            pystray.MenuItem(
                "⏸ Пауза",
                lambda *_: self._action_pause(),
                enabled=lambda item: self._state == "recording",
            ),
            pystray.MenuItem(
                "▶ Продолжить",
                lambda *_: self._action_resume(),
                enabled=lambda item: self._state == "paused",
            ),
            pystray.MenuItem(
                "⏹ Стоп",
                lambda *_: self._action_stop(),
                enabled=lambda item: self._state in ("recording", "paused"),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("⚙ Настройки", lambda *_: self._on_settings()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("✖ Выход", lambda *_: self._action_quit()),
        )

    def _action_start(self):
        self._state = "recording"
        self._refresh_menu()
        self._on_start()

    def _action_pause(self):
        self._state = "paused"
        self._refresh_menu()
        self._on_pause()

    def _action_resume(self):
        self._state = "recording"
        self._refresh_menu()
        self._on_pause()  # toggle pause

    def _action_stop(self):
        self._state = "stopped"
        self._refresh_menu()
        self._on_stop()

    def _action_quit(self):
        self._on_quit()
        if self._icon:
            self._icon.stop()

    def _refresh_menu(self):
        if self._icon:
            self._icon.menu = self._build_menu()
            self._icon.update_menu()

    def set_state(self, state: str) -> None:
        """External state update: 'stopped' | 'recording' | 'paused'."""
        self._state = state
        self._refresh_menu()

    def stop(self) -> None:
        if self._icon:
            self._icon.stop()
