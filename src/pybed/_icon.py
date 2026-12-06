'''
pybed: icon conversion to ICNS using macOS sips/iconutil
'''

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

# _ICONSET_SIZES: (filename, pixel size) pairs for a complete .iconset
_ICONSET_SIZES: tuple[tuple[str, int], ...] = (
    ('icon_16x16.png', 16),
    ('icon_16x16@2x.png', 32),
    ('icon_32x32.png', 32),
    ('icon_32x32@2x.png', 64),
    ('icon_128x128.png', 128),
    ('icon_128x128@2x.png', 256),
    ('icon_256x256.png', 256),
    ('icon_256x256@2x.png', 512),
    ('icon_512x512.png', 512),
    ('icon_512x512@2x.png', 1024),
)


# to_icns: write an .icns file for the given image (png, jpg, etc) or .icns source
def to_icns(source: Path, destination: Path) -> None:
    if source.suffix.lower() == '.icns':
        shutil.copyfile(source, destination)
        return
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / 'icon.iconset'
        iconset.mkdir()
        for filename, size in _ICONSET_SIZES:
            subprocess.run(
                ['sips', '-s', 'format', 'png', '-z', str(size), str(size), str(source), '--out', str(iconset / filename)],
                check=True,
                capture_output=True,
            )
        subprocess.run(
            ['iconutil', '-c', 'icns', str(iconset), '-o', str(destination)],
            check=True,
            capture_output=True,
        )
