'''
pybed: tests for Pybed dataclass (defaults, immutability, icon resolution)
'''

import dataclasses
import hashlib
from pathlib import Path

import pytest

from pybed import Pybed
from pybed._pybed import _PLACEHOLDER_ICON


# test_defaults: only name is required, other fields have documented defaults
def test_defaults() -> None:
    app = Pybed(name='Demo')
    assert app.icon is None
    assert app.bundle_id is None
    assert app.show_in_dock is True
    assert app.keep_bundle is True


# test_frozen: instances cannot be mutated
def test_frozen() -> None:
    app = Pybed(name='Demo')
    with pytest.raises(dataclasses.FrozenInstanceError):
        app.name = 'Other'  # type: ignore[misc]


# test_placeholder_exists: the bundled fallback icon ships with the package
def test_placeholder_exists() -> None:
    assert _PLACEHOLDER_ICON.is_file()
    assert _PLACEHOLDER_ICON.suffix == '.icns'


# test_icon_default: no icon given falls back to the placeholder
def test_icon_default() -> None:
    assert Pybed(name='Demo')._icon_path() == _PLACEHOLDER_ICON


# test_icon_str_and_pathlike: str and Path inputs resolve to the same absolute path
def test_icon_str_and_pathlike(png_icon: Path) -> None:
    assert Pybed(name='Demo', icon=str(png_icon))._icon_path() == png_icon.resolve()
    assert Pybed(name='Demo', icon=png_icon)._icon_path() == png_icon.resolve()


# test_icon_relative: relative paths resolve against the current directory
def test_icon_relative(png_icon: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(png_icon.parent)
    assert Pybed(name='Demo', icon='icon.png')._icon_path() == png_icon.resolve()


# test_icon_expanduser: a leading ~ expands to the home directory
def test_icon_expanduser(png_icon: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('HOME', str(png_icon.parent))
    monkeypatch.setenv('USERPROFILE', str(png_icon.parent))
    assert Pybed(name='Demo', icon='~/icon.png')._icon_path() == png_icon.resolve()


# test_icon_missing: an explicit but missing icon is an error, never a silent fallback
def test_icon_missing(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match='icon file not found'):
        Pybed(name='Demo', icon=tmp_path / 'nope.png')._icon_path()


# test_launch_context: the launch context reflects the current process and icon
def test_launch_context() -> None:
    launch = Pybed(name='Demo')._launch()
    assert set(launch) == {'python', 'entry', 'cwd', 'path', 'icon_digest'}
    assert launch['icon_digest'] == hashlib.sha256(_PLACEHOLDER_ICON.read_bytes()).hexdigest()
