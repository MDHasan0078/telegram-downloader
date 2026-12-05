"""Dependency checks with per-OS install guidance.

If something is missing the app shows the exact command for the user's OS
(apt / dnf / pacman / brew / winget / pkg) instead of a generic error.
"""
from __future__ import annotations

import importlib.util
import platform
import re
import sys
from dataclasses import dataclass


def _strip_ansi(s: str) -> str:
    # A hostile/corrupt ffmpeg could echo ANSI escapes in its version line;
    # the dep status is rendered in GUI/CLI, keep it display-safe.
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]|[\x00-\x1f\x7f]", "", s).strip()


@dataclass
class DepStatus:
    name: str
    ok: bool
    version: str = ""
    hint: str = ""
    install_linux: str = ""
    install_macos: str = ""
    install_windows: str = ""
    install_android: str = ""
    required: bool = False

    def install_for_current_os(self) -> str:
        sysname = platform.system().lower()
        # A phone reports Linux to Python, so `platform.system()` cannot tell
        # it from a desktop. Both the Android runtime (ANDROID_PRIVATE) and
        # Termux (PREFIX) are recognised; neither offers pip to a normal user.
        if _on_android():
            return self.install_android or self.install_linux
        if sysname == "darwin":
            return self.install_macos
        if sysname == "windows":
            return self.install_windows
        return self.install_linux


def _has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _on_android() -> bool:
    """Whether this is an Android phone, not a desktop that says 'Linux'.

    The APK's Python is embedded (serious_python), so CPython has no
    `getandroidapilevel`; the Android runtime still sets ANDROID_PRIVATE
    in every app, and Termux sets PREFIX. ANDROID_ROOT is deliberately
    NOT used: it names the SDK directory and is set on build machines.
    """
    import os
    if hasattr(sys, "getandroidapilevel"):
        return True
    return bool(os.environ.get("ANDROID_PRIVATE")
                or "com.termux" in os.environ.get("PREFIX", ""))


def check_all() -> list[DepStatus]:
    results: list[DepStatus] = []

    # Python
    results.append(DepStatus(
        name="Python 3.10+",
        ok=sys.version_info >= (3, 10),
        version=platform.python_version(),
        hint="Upgrade Python to 3.10 or newer.",
        install_linux="sudo apt install python3 python3-venv  # Debian/Ubuntu",
        install_macos="brew install python@3.12",
        install_windows="winget install Python.Python.3.12",
        install_android="pkg install python",
    ))

    # ffmpeg (only needed for modes 2/3; mode 1 works without it)
    # Reuse converter's single _bin() resolution (avoids a TOCTOU double
    # resolve) and require REAL output: a present-but-broken binary
    # (non-zero exit) is reported as missing so the user fixes it instead of
    # the app silently treating an empty version as OK.
    from .converter import has_ffmpeg as _has_ffmpeg, ffmpeg_version as _ffmpeg_version
    raw_ver = _ffmpeg_version()
    ff_ok = _has_ffmpeg() and bool(raw_ver)
    if raw_ver:
        ff_ver = _strip_ansi(raw_ver)[:40]
    else:
        ff_ver = ""
    results.append(DepStatus(
        name="ffmpeg (for MP4 modes 2/3)",
        ok=ff_ok,
        version=ff_ver,
        hint="Original downloads (mode 1) work without ffmpeg. Install it for compression.",
        install_linux="sudo apt install ffmpeg  # Debian/Ubuntu  |  sudo dnf install ffmpeg  |  sudo pacman -S ffmpeg",
        install_macos="brew install ffmpeg",
        install_windows="winget install Gyan.FFmpeg",
        install_android="pkg install ffmpeg",
    ))

    # Telethon (required)
    telethon_ver = ""
    if _has_module("telethon"):
        try:
            telethon_ver = __import__("telethon").__version__
        except Exception:
            telethon_ver = "(installed, version unknown)"
    results.append(DepStatus(
        name="telethon (required)",
        ok=_has_module("telethon"),
        version=telethon_ver,
        hint=("Python Telegram client library. Bundled in the distributed build; "
              "nothing to install."),
        install_linux="Bundled in the .deb/.apk. From source: pip install -U telethon",
        install_macos="Bundled in the distributed build. From source: pip install -U telethon",
        install_windows="Bundled in the distributed build. From source: pip install -U telethon",
        install_android="Bundled in the APK; phones cannot install Python packages",
        required=True,
    ))

    # cryptg (optional speed-up)
    results.append(DepStatus(
        name="cryptg (optional, faster transfers)",
        ok=_has_module("cryptg"),
        version="",
        hint=("Faster crypto. Bundled as a prebuilt binary in the .deb; the APK "
              "uses Telethon's bundled pure-Python crypto."),
        install_linux="Bundled prebuilt in the .deb; from source: pip install -U cryptg",
        install_macos="Bundled in the distributed build. From source: pip install -U cryptg",
        install_windows="Bundled in the distributed build. From source: pip install -U cryptg",
        install_android="Bundled in the APK; phones cannot install Python packages",
    ))

    # flet (GUI only)
    results.append(DepStatus(
        name="flet (GUI only)",
        ok=_has_module("flet"),
        version="",
        hint=("Needed only for `tg-dl gui`; flet and flet-desktop are both "
              "bundled, so the GUI never fetches a package at runtime."),
        install_linux="Bundled in the .deb. From source: pip install -U 'telegram-downloader[gui]'",
        install_macos="Bundled in the distributed build. From source: pip install -U 'telegram-downloader[gui]'",
        install_windows="Bundled in the distributed build. From source: pip install -U 'telegram-downloader[gui]'",
        install_android="Bundled in the APK; phones cannot install Python packages",
    ))
    return results


def missing_required() -> list[DepStatus]:
    return [d for d in check_all() if d.required and not d.ok]
