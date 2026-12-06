'''
pybed: test import of Pybed
'''

from dataclasses import is_dataclass

from pybed import Pybed


# test_public_api: Pybed is exported and is a dataclass
def test_public_api() -> None:
    assert is_dataclass(Pybed)
