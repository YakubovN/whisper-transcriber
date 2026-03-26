"""Windows autostart via HKCU Run registry key."""
from __future__ import annotations

import sys
from pathlib import Path

APP_NAME = "Транскрибатор"
REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _get_run_command() -> str:
    exe = Path(sys.executable)
    # use pythonw.exe for no-console start
    pythonw = exe.parent / "pythonw.exe"
    if not pythonw.exists():
        pythonw = exe
    main = Path(__file__).parent.parent / "main.py"
    return f'"{pythonw}" "{main}"'


def enable_autostart() -> None:
    try:
        import winreg  # type: ignore

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, REG_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, _get_run_command())
    except Exception:
        pass


def disable_autostart() -> None:
    try:
        import winreg  # type: ignore

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, REG_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, APP_NAME)
    except Exception:
        pass


def is_autostart_enabled() -> bool:
    try:
        import winreg  # type: ignore

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except Exception:
        return False
