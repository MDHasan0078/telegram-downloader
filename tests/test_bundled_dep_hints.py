"""The dependency screen must not ask a phone user to install Python packages.

Both distributed artifacts are self-contained: the .deb ships a hashed
wheelhouse that run.sh installs with --no-index, and the APK bundles
site-packages into the app. So the rows must not tell a user to run pip,
and a phone must be recognised as a phone (Python reports "Linux" on
Android, and the embedded CPython has no getandroidapilevel).
"""
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

from telegram_downloader import deps as deps_mod  # noqa: E402


def test_android_is_detected_without_the_cpypyon_api(monkeypatch):
    from telegram_downloader import deps as d

    monkeypatch.delattr("sys.getandroidapilevel", raising=False)
    monkeypatch.delenv("ANDROID_PRIVATE", raising=False)
    monkeypatch.delenv("PREFIX", raising=False)
    assert d._on_android() is False

    monkeypatch.setenv("ANDROID_PRIVATE", "/data/user/0/com.example")
    assert d._on_android() is True

    monkeypatch.delenv("ANDROID_PRIVATE", raising=False)
    monkeypatch.setenv("PREFIX", "/data/data/com.termux/files/usr")
    assert d._on_android() is True

    # ANDROID_ROOT is the SDK directory and is set on build machines too.
    monkeypatch.delenv("PREFIX", raising=False)
    monkeypatch.setenv("ANDROID_ROOT", "/opt/android-sdk")
    assert d._on_android() is False


def test_install_hints_never_tell_a_phone_user_to_run_pip(monkeypatch):
    monkeypatch.setattr(deps_mod, "_on_android", lambda: True)
    rows = deps_mod.check_all()
    for d in rows:
        hint = d.install_for_current_os().lower()
        assert "pip install" not in hint, (d.name, hint)
        assert "apt install" not in hint, (d.name, hint)


def test_desktop_hints_mention_where_the_deps_come_from():
    rows = {d.name: d for d in deps_mod.check_all()}
    telethon = next(d for n, d in rows.items() if n.startswith("telethon"))
    assert "Bundled" in telethon.install_for_current_os()
    cryptg = next(d for n, d in rows.items() if n.startswith("cryptg"))
    assert "Bundled" in cryptg.install_for_current_os()
    flet = next(d for n, d in rows.items() if n.startswith("flet"))
    assert "Bundled" in flet.install_for_current_os()
