"""Create a Windows desktop shortcut (.lnk) via PowerShell COM."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

APP_NAME = "Транскрибатор"


def _desktop() -> Path:
    return Path(os.environ.get("USERPROFILE", Path.home())) / "Desktop"


def shortcut_exists() -> bool:
    return (_desktop() / f"{APP_NAME}.lnk").exists()


def create_desktop_shortcut() -> bool:
    """Create .lnk on Desktop if it doesn't exist. Returns True on success."""
    if shortcut_exists():
        return True

    shortcut_path = _desktop() / f"{APP_NAME}.lnk"
    main_py = (Path(__file__).parent.parent / "main.py").resolve()
    exe = Path(sys.executable).resolve()
    pythonw = exe.parent / "pythonw.exe"
    if not pythonw.exists():
        pythonw = exe

    # Escape backslashes for PowerShell string
    def ps_str(p: Path) -> str:
        return str(p).replace("'", "''")

    ps = f"""
$ws = New-Object -ComObject WScript.Shell
$s  = $ws.CreateShortcut('{ps_str(shortcut_path)}')
$s.TargetPath      = '{ps_str(pythonw)}'
$s.Arguments       = '"{ps_str(main_py)}"'
$s.WorkingDirectory= '{ps_str(main_py.parent)}'
$s.Description     = 'Транскрибатор — локальная транскрипция речи'
$s.Save()
"""
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
            capture_output=True,
            timeout=10,
        )
        return result.returncode == 0
    except Exception:
        return False
