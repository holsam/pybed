'''
pybed: shared pytest fixtures
'''

import struct
import zlib
from pathlib import Path

import pytest

import pybed._pybed as pybed_module


# bundle_root: redirect generated bundles into a temp dir
@pytest.fixture(autouse=True)
def bundle_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / 'bundles'
    monkeypatch.setattr(pybed_module, '_ROOT', root)
    return root


# png_icon: a valid 64x64 solid colour PNG
@pytest.fixture
def png_icon(tmp_path: Path) -> Path:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack('>I', len(data)) + body + struct.pack('>I', zlib.crc32(body))

    size = 64
    raw = b''.join(b'\x00' + b'\x10\x80\xf0\xff' * size for _ in range(size))
    header = struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0)
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')
    path = tmp_path / 'icon.png'
    path.write_bytes(png)
    return path
