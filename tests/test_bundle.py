'''
pybed: tests for building real .app bundles
'''

import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pybed import Pybed
from pybed._pybed import _PLACEHOLDER_ICON

pytestmark = pytest.mark.skipif(sys.platform != 'darwin', reason='Requires macOS tools (sips, iconutil, codesign)')


# plist: parse a bundle's Info.plist
def plist(bundle: Path) -> dict[str, object]:
    return plistlib.loads((bundle / 'Contents' / 'Info.plist').read_bytes())


# test_layout: a build produces the expected files under root
def test_layout(bundle_root: Path) -> None:
    bundle = Pybed(name='Demo App')._build()
    assert bundle == bundle_root / 'Demo App.app'
    launcher = bundle / 'Contents' / 'MacOS' / 'launcher'
    assert launcher.stat().st_mode & 0o111
    assert (bundle / 'Contents' / 'Resources' / 'icon.icns').is_file()
    assert (bundle / 'Contents' / 'Resources' / 'pybed.json').is_file()
    assert launcher.read_text().startswith('#!/bin/sh')


# test_info_plist: identity keys, with a derived default bundle id
def test_info_plist() -> None:
    info = plist(Pybed(name='Demo App')._build())
    assert info['CFBundleName'] == 'Demo App'
    assert info['CFBundleDisplayName'] == 'Demo App'
    assert info['CFBundleIdentifier'] == 'local.pybed.demo-app'
    assert info['CFBundleExecutable'] == 'launcher'
    assert info['CFBundleIconFile'] == 'icon'


# test_bundle_id_override: an explicit bundle id wins
def test_bundle_id_override() -> None:
    assert plist(Pybed(name='Demo', bundle_id='com.example.demo')._build())['CFBundleIdentifier'] == 'com.example.demo'


# test_show_in_dock: LSUIElement is the inverse of show_in_dock
@pytest.mark.parametrize('show', [True, False])
def test_show_in_dock(show: bool) -> None:
    assert plist(Pybed(name='Demo', show_in_dock=show)._build())['LSUIElement'] is (not show)

# test_placeholder_icon: with no icon, the bundle carries the bundled placeholder
def test_placeholder_icon() -> None:
    bundle = Pybed(name='Demo')._build()
    assert (bundle / 'Contents' / 'Resources' / 'icon.icns').read_bytes() == _PLACEHOLDER_ICON.read_bytes()


# test_png_icon: a PNG is converted to a real icns
def test_png_icon(png_icon: Path) -> None:
    bundle = Pybed(name='Demo', icon=png_icon)._build()
    assert (bundle / 'Contents' / 'Resources' / 'icon.icns').read_bytes()[:4] == b'icns'


# test_icns_icon: an icns source is copied as-is
def test_icns_icon(tmp_path: Path) -> None:
    source = tmp_path / 'mine.icns'
    shutil.copyfile(_PLACEHOLDER_ICON, source)
    bundle = Pybed(name='Demo', icon=source)._build()
    assert (bundle / 'Contents' / 'Resources' / 'icon.icns').read_bytes() == source.read_bytes()


# test_missing_icon: fails before touching any existing bundle
def test_missing_icon(tmp_path: Path, bundle_root: Path) -> None:
    with pytest.raises(FileNotFoundError):
        Pybed(name='Demo', icon=tmp_path / 'nope.png')._build()
    assert not (bundle_root / 'Demo.app').exists()

# test_reuse: an identical definition reuses the bundle on disk
def test_reuse() -> None:
    app = Pybed(name='Demo')
    bundle = app._build()
    sentinel = bundle / 'sentinel'
    sentinel.write_text('x')
    assert app._build() == bundle
    assert sentinel.exists()


# test_rebuild_on_change: a changed definition or launch context rebuilds from scratch
def test_rebuild_on_change(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bundle = Pybed(name='Demo')._build()
    sentinel = bundle / 'sentinel'

    sentinel.write_text('x')
    Pybed(name='Demo', show_in_dock=False)._build()
    assert not sentinel.exists()

    sentinel.write_text('x')
    monkeypatch.chdir(tmp_path)
    Pybed(name='Demo', show_in_dock=False)._build()
    assert not sentinel.exists()


# test_codesign: the ad-hoc signature verifies
@pytest.mark.skipif(shutil.which('codesign') is None, reason='codesign not available')
def test_codesign() -> None:
    bundle = Pybed(name='Demo')._build()
    result = subprocess.run(['codesign', '--verify', '--deep', '--strict', str(bundle)], capture_output=True, check=False)
    assert result.returncode == 0, result.stderr
