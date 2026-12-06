'''
pybed: tests for Pybed.run control flow
'''

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import pybed._pybed as pybed_module
from pybed import Pybed


# forbid: stand-in that fails the test if called
def forbid(*args: object, **kwargs: object) -> None:
    raise AssertionError('must not be called')


# test_off_macos_runs_main: no-op wrapper on other platforms
@pytest.mark.parametrize('platform', ['linux', 'win32'])
def test_off_macos_runs_main(monkeypatch: pytest.MonkeyPatch, platform: str) -> None:
    monkeypatch.setattr(sys, 'platform', platform)
    monkeypatch.setattr(subprocess, 'run', forbid)
    monkeypatch.setattr(Pybed, '_build', forbid)
    assert Pybed(name='Demo').run(lambda: 42) == 42


# test_inside_stub_runs_main: PYBED_ACTIVE means we are the relaunched process
def test_inside_stub_runs_main(monkeypatch: pytest.MonkeyPatch) -> None:
    applied: list[bool] = []
    monkeypatch.setattr(sys, 'platform', 'darwin')
    monkeypatch.setenv('PYBED_ACTIVE', '1')
    monkeypatch.setattr(pybed_module, '_apply_runtime_identity', lambda: applied.append(True))
    monkeypatch.setattr(Pybed, '_build', forbid)
    assert Pybed(name='Demo').run(lambda: 'ok') == 'ok'
    assert applied == [True]

# relaunch: fake the macOS parent process, returning the recorded subprocess calls and the bundle
@pytest.fixture
def relaunch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> SimpleNamespace:
    bundle = tmp_path / 'Demo.app'
    bundle.mkdir()
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs: object) -> SimpleNamespace:
        calls.append(cmd)
        return SimpleNamespace(returncode=3)

    monkeypatch.setattr(sys, 'platform', 'darwin')
    monkeypatch.delenv('PYBED_ACTIVE', raising=False)
    monkeypatch.setattr(sys, 'argv', ['prog', '--flag', 'x'])
    monkeypatch.setattr(subprocess, 'run', fake_run)
    monkeypatch.setattr(Pybed, '_build', lambda self: bundle)
    return SimpleNamespace(bundle=bundle, calls=calls)
    

# test_relaunch_command: parent opens the bundle with the original arguments and mirrors the exit code
def test_relaunch_command(relaunch: SimpleNamespace) -> None:
    with pytest.raises(SystemExit) as exc:
        Pybed(name='Demo').run(forbid)  # main must not run in the parent
    assert exc.value.code == 3
    assert relaunch.calls == [['open', '-W', '-n', str(relaunch.bundle), '--args', '--flag', 'x']]


# test_keep_bundle_default: the bundle stays on disk after the run
def test_keep_bundle_default(relaunch: SimpleNamespace) -> None:
    with pytest.raises(SystemExit):
        Pybed(name='Demo').run(forbid)
    assert relaunch.bundle.exists()
    assert len(relaunch.calls) == 1


# test_keep_bundle_false: the bundle is unregistered and deleted after the run
def test_keep_bundle_false(relaunch: SimpleNamespace) -> None:
    with pytest.raises(SystemExit):
        Pybed(name='Demo', keep_bundle=False).run(forbid)
    assert not relaunch.bundle.exists()
    assert relaunch.calls[1] == [pybed_module._LSREGISTER, '-u', str(relaunch.bundle)]
