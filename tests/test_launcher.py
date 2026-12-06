'''
pybed: tests for generated launcher shell script
'''

import shlex

from pybed import Pybed

# LAUNCH: a fixed launch context
LAUNCH = {'python': '/usr/bin/python3', 'entry': '-m pkg', 'cwd': '/tmp/work', 'path': '/usr/bin:/bin', 'icon_digest': 'abc'}


# test_shape: shebang first, exec last with arguments forwarded
def test_shape() -> None:
    lines = Pybed(name='Demo')._launcher_script(LAUNCH).splitlines()
    assert lines[0] == '#!/bin/sh'
    assert lines[-1] == 'exec /usr/bin/python3 -m pkg "$@"'


# test_environment: exports the marker, name, PATH and icon location
def test_environment() -> None:
    script = Pybed(name='Demo')._launcher_script(LAUNCH)
    assert 'cd /tmp/work || exit 1' in script
    assert 'export PATH=/usr/bin:/bin' in script
    assert 'export PYBED_ACTIVE=1' in script
    assert 'export PYBED_NAME=Demo' in script
    assert 'export PYBED_ICON="$(dirname "$0")/../Resources/icon.icns"' in script


# test_quoting: awkward names and paths survive shell quoting
def test_quoting() -> None:
    launch = {**LAUNCH, 'cwd': '/tmp/my dir', 'python': '/opt/py thon/bin/python'}
    script = Pybed(name="Bob's App")._launcher_script(launch)
    lines = script.splitlines()
    assert shlex.split(lines[1]) == ['cd', '/tmp/my dir', '||', 'exit', '1']
    assert shlex.split(lines[4]) == ['export', "PYBED_NAME=Bob's App"]
    assert shlex.split(lines[-1])[:2] == ['exec', '/opt/py thon/bin/python']
