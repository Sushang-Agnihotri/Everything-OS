"""Optional "start with Windows": one small script in the user's Startup folder, removed when turned off."""
import os
import sys
from pathlib import Path

from . import core

BACKEND = Path(__file__).resolve().parents[1]


def _script() -> Path | None:
    appdata = os.environ.get("APPDATA")
    if sys.platform != "win32" or not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "EverythingOS.cmd"


def status():
    path = _script()
    return {"supported": path is not None, "enabled": bool(path and path.exists())}


def set_enabled(enabled: bool):
    path = _script()
    if path is None:
        raise RuntimeError("Start with Windows is only available on Windows")
    if enabled:
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        if "%" in f"{BACKEND}{pythonw}":
            raise RuntimeError("Move Everything OS to a folder without % in its name first")
        path.parent.mkdir(parents=True, exist_ok=True)
        # utf-8 code page so folders with non-English names work
        path.write_text(f'@echo off\nchcp 65001 >nul\ncd /d "{BACKEND}"\nstart "" "{pythonw}" -m eos --background\n',
                        encoding="utf-8")
    else:
        path.unlink(missing_ok=True)
    core.audit("autostart", "on" if enabled else "off")
    return status()
