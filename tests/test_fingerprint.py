'''
pybed: tests for rebuild fingerprint
'''

import dataclasses

import pytest

from pybed import Pybed

# LAUNCH: a fixed launch context so fingerprints depend only on what each test varies
LAUNCH = {'python': '/usr/bin/python3', 'entry': '-m pkg', 'cwd': '/tmp', 'path': '/usr/bin', 'icon_digest': 'abc'}


# test_stable: equal inputs give equal fingerprints
def test_stable() -> None:
    assert Pybed(name='a')._fingerprint(LAUNCH) == Pybed(name='a')._fingerprint(dict(LAUNCH))


# test_definition_changes: each user-facing field that shapes the bundle changes the fingerprint
@pytest.mark.parametrize(
    'change',
    [{'name': 'b'}, {'bundle_id': 'x.y'}, {'show_in_dock': False}, {'icon': 'other.png'}],
)
def test_definition_changes(change: dict[str, object]) -> None:
    base = Pybed(name='a')
    assert dataclasses.replace(base, **change)._fingerprint(LAUNCH) != base._fingerprint(LAUNCH)


# test_launch_changes: each launch context key changes the fingerprint
@pytest.mark.parametrize('key', list(LAUNCH))
def test_launch_changes(key: str) -> None:
    app = Pybed(name='a')
    assert app._fingerprint({**LAUNCH, key: 'changed'}) != app._fingerprint(LAUNCH)
