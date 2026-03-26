"""Global hotkey management via the keyboard library."""
from __future__ import annotations

from typing import Callable, Optional


class HotkeyManager:
    def __init__(self) -> None:
        self._hotkey: Optional[str] = None
        self._hook_id = None

    def register(self, hotkey: str, callback: Callable[[], None]) -> bool:
        """Register (or re-register) a global hotkey. Returns True on success."""
        self.unregister()
        try:
            import keyboard  # type: ignore

            self._hotkey = hotkey.lower().replace(" ", "")
            self._hook_id = keyboard.add_hotkey(
                self._hotkey, callback, suppress=False
            )
            return True
        except Exception:
            return False

    def unregister(self) -> None:
        if self._hotkey is not None:
            try:
                import keyboard  # type: ignore

                keyboard.remove_hotkey(self._hotkey)
            except Exception:
                pass
            self._hotkey = None
            self._hook_id = None
