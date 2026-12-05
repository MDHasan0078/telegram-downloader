"""Prove from the source tree that both distributables are self-contained.

The .deb and the .apk must never need to install a Python package on the
user's device. CI checks the built artifacts themselves (run.sh's offline
venv import in the `deb` job, assets/sitepackages.zip in the `apk` job), but
those checks only run in those jobs. These assertions run with every test,
need no network, no pip and no installed distribution: they read only the
lock file and wheels/ that the builders consume. A lock pin with no wheel,
a checksum that no longer matches, or a missing cryptg ABI would otherwise
be invisible until a user's first launch tried -- and failed to reach PyPI.
"""
from __future__ import annotations

import hashlib
import pathlib
import re

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
WHEELS = REPO / "wheels"
LOCK = REPO / "requirements-runtime.lock"

GUI_DISTRIBUTIONS = ("flet-desktop", "rich", "pygments", "markdown-it-py", "mdurl")
CRYPTG_ABIS = ("cp310", "cp311", "cp312", "cp313")


def _normalise(name: str) -> str:
    """Wheel filenames escape '-' as '_'; lock pins may use either separator."""
    return name.replace("_", "-").replace(".", "-").lower()


def _wheel_distributions() -> dict[str, list[str]]:
    """Map each vendored distribution name to its wheel filenames."""
    result: dict[str, list[str]] = {}
    for path in WHEELS.glob("*.whl"):
        # Same first-field extraction as scripts/build-deb.sh (lines 107-133).
        name = _normalise(path.name[:-4].split("-")[0])
        result.setdefault(name, []).append(path.name)
    return result


def _locked_pins() -> list[str]:
    """Extract pinned distribution names, reusing build-deb.sh's parser."""
    pins = []
    for raw in LOCK.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip().rstrip("\\").strip()
        if not line or line.startswith("--hash"):
            continue
        match = re.match(r"^([A-Za-z0-9._-]+)==", line)
        if match:
            pins.append(_normalise(match.group(1)))
    return pins


def test_every_locked_distribution_has_a_vendored_wheel():
    """A pin with no wheel makes run.sh's --no-index install fail at launch."""
    have = _wheel_distributions()
    missing = sorted({pin for pin in _locked_pins() if pin not in have})
    assert not missing, (
        "requirements-runtime.lock pins distributions with no wheel in "
        f"wheels/: {missing}. The offline install would fail; "
        "re-vendor them before shipping."
    )


def test_sha256sums_matches_the_actual_wheel_files():
    """Both directions matter: a listed file must exist and an existing file
    must be listed, or an unhashed wheel can be picked up as an install source
    (PIP_FIND_LINKS in build-apk.sh) without ever being verified."""
    manifest: dict[str, str] = {}
    for raw in (WHEELS / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        parts = raw.split(maxsplit=1)
        assert len(parts) == 2, f"malformed SHA256SUMS line: {raw!r}"
        digest, name = parts
        manifest[name.strip()] = digest.lower()

    actual = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in WHEELS.glob("*.whl")
    }
    listed = set(manifest)
    present = set(actual)
    assert listed == present, (
        "wheels/SHA256SUMS and wheels/ disagree: "
        f"listed but absent={sorted(listed - present)}, "
        f"present but unlisted={sorted(present - listed)}"
    )
    mismatched = sorted(name for name in present if manifest[name] != actual[name])
    assert not mismatched, (
        f"wheels/SHA256SUMS hashes do not match the wheel bytes: {mismatched}"
    )


@pytest.mark.parametrize("abi", CRYPTG_ABIS)
def test_cryptg_has_a_prebuilt_wheel_for(abi):
    """cryptg is compiled, so each supported CPython needs its own wheel.
    A missing ABI silently falls back to Telethon's slower pure-Python crypto
    on that interpreter -- or breaks --only-binary installs entirely."""
    matches = sorted(WHEELS.glob(f"cryptg-*-{abi}-{abi}-*.whl"))
    assert matches, (
        f"no prebuilt cryptg wheel for {abi} in wheels/. Every CPython in "
        f"{CRYPTG_ABIS} must have one or the 'speed' extra is not self-contained."
    )


@pytest.mark.parametrize("name", GUI_DISTRIBUTIONS)
def test_gui_dependency_wheel_is_vendored(name):
    """The GUI closure must ship with the .deb, not be fetched on first use."""
    assert _wheel_distributions().get(name), (
        f"no wheel for {name} in wheels/; `tg-dl gui` would need PyPI on the "
        "user's device."
    )
