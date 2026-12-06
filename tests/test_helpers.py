'''
pybed: tests for module-level helpers (_slug, _entry)
'''

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from pybed._pybed import _entry, _slug


# test_slug: names become lowercase, hyphen-separated identifiers
@pytest.mark.parametrize(
    ('name', 'expected'),
    [
        ('My App', 'my-app'),
        ('  Hello, World!  ', 'hello-world'),
        ('already-fine', 'already-fine'),
        ('Ünï', 'n'),
        ('!!!', 'app'),
        ('', 'app'),
    ],
)
def test_slug(name: str, expected: str) -> None:
    assert _slug(name) == expected


# test_entry_module: running under -m re-runs the module
def test_entry_module(monkeypatch: pytest.MonkeyPatch) -> None:
    main = SimpleNamespace(__spec__=SimpleNamespace(name='pkg.app'))
    monkeypatch.setitem(sys.modules, '__main__', main)
    assert _entry() == ('-m', 'pkg.app')


# test_entry_package_main: pkg.__main__ is reported as the package
def test_entry_package_main(monkeypatch: pytest.MonkeyPatch) -> None:
    main = SimpleNamespace(__spec__=SimpleNamespace(name='pkg.__main__'))
    monkeypatch.setitem(sys.modules, '__main__', main)
    assert _entry() == ('-m', 'pkg')


# test_entry_script: running a script file re-runs its resolved path
def test_entry_script(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setitem(sys.modules, '__main__', SimpleNamespace(__spec__=None))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, 'argv', ['script.py'])
    assert _entry() == (str((tmp_path / 'script.py').resolve()),)
