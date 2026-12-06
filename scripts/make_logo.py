#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.14"
# dependencies = []
# ///
'''
pybed: render the Pybed logo to a 1024px PNG and an .icns file
'''

import argparse
import math
import random
import struct
import subprocess
import tempfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

# -- Colours (r, g, b) --
# _BG_COLOUR: icon body background
_BG_COLOUR = (51.0, 51.0, 51.0)
# _P_COLOUR: the P (outer window)
_P_COLOUR = (48.0, 105.0, 152.0)
# _PANE_COLOUR: the inner pane
_PANE_COLOUR = (255.0, 212.0, 59.0)

# -- Canvas and lighting --
# _SIZE: canvas edge in pixels
_SIZE = 1024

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
# _BODY: macOS icon body (centre x, centre y, half size, corner radius) on a 1024px canvas
_BODY = (512.0, 512.0, 412.0, 185.0)
# _LIGHT: unit vector pointing towards the light (upper left, image y runs down)
_LIGHT = (-0.62, -0.78)
# _GLOW_CENTRE, _GLOW_RADIUS, _GLOW_STRENGTH: soft brightening of the background near the light (strength in 0 to 255 levels)
_GLOW_CENTRE = (330.0, 270.0)
_GLOW_RADIUS = 620.0
_GLOW_STRENGTH = 28.05

# -- Geometry: rounded rectangles as (x0, y0, x1, y1, corner radius) --
# _P_BOWL, _P_STEM: the two rectangles that make the P
_P_BOWL = (292.0, 248.0, 732.0, 628.0, 120.0)
_P_STEM = (292.0, 400.0, 422.0, 776.0, 64.0)
# _P_JOIN_RADIUS: radius of the rounded inner corner where the stem meets the bowl
_P_JOIN_RADIUS = 64.0
# _P_CHANNEL: negative space cut out of the P, the pane inflated by a constant gap
_P_CHANNEL = (422.0, 344.0, 636.0, 532.0, 54.0)
# _PANE: the inner window that sits inside the channel
_PANE = (452.0, 374.0, 606.0, 502.0, 24.0)

# -- Material (opacity 0 to 1; sheen is a brightening towards the top of the P) --
# _P_OPACITY, _PANE_OPACITY: how much each window covers what is behind it
_P_OPACITY = 0.84
_PANE_OPACITY = 0.92
# _P_SHEEN_STRENGTH, _P_SHEEN_REACH: top-down brightening of the P, fading out over reach px
_P_SHEEN_STRENGTH = 0.16
_P_SHEEN_REACH = 300.0
# _Shadow: drop shadow cast away from _LIGHT (offset and blur in px, the shadow fades out over about half the blur)
@dataclass(frozen=True)
class _Shadow:
    offset: float
    blur: float
    opacity: float
# _P_SHADOW: shadow of the P onto the background
_P_SHADOW = _Shadow(offset=22.0, blur=60.0, opacity=0.5)
# _PANE_SHADOW: shadow of the pane onto the channel floor (opacity 0 keeps the channel flat)
_PANE_SHADOW = _Shadow(offset=10.0, blur=30.0, opacity=0.35)
# _Edge: edge treatment (widths in px): glow all round, specular on lit edges, dark rim on far edges
@dataclass(frozen=True)
class _Edge:
    glow: float
    glow_width: float
    specular: float
    specular_width: float
    rim: float
    rim_width: float
    rim_colour: tuple[float, float, float]
# _P_EDGE, _PANE_EDGE: edge treatment for each window
_P_EDGE = _Edge(0.22, 12.0, 0.95, 3.5, 0.4, 6.0, (36.0, 44.0, 140.0))
_PANE_EDGE = _Edge(0.15, 8.0, 0.7, 3.0, 0.3, 5.0, (30.0, 30.0, 30.0))
# _GLYPH_BOX: glyph bounds plus shadow reach, the only region that needs glyph shading
_GLYPH_BOX = (
    int(min(_P_BOWL[0], _P_STEM[0]) - _P_SHADOW.offset - _P_SHADOW.blur / 2),
    int(min(_P_BOWL[1], _P_STEM[1]) - _P_SHADOW.offset - _P_SHADOW.blur / 2),
    int(max(_P_BOWL[2], _P_STEM[2]) + _P_SHADOW.offset + _P_SHADOW.blur / 2) + 1,
    int(max(_P_BOWL[3], _P_STEM[3]) + _P_SHADOW.offset + _P_SHADOW.blur / 2) + 1,
)

# -- Distance functions (signed, negative inside) --
# _rrect: distance to a rounded rectangle
def _rrect(x: float, y: float, rect: tuple[float, float, float, float, float]) -> float:
    x0, y0, x1, y1, r = rect
    qx = abs(x - (x0 + x1) / 2) - (x1 - x0) / 2 + r
    qy = abs(y - (y0 + y1) / 2) - (y1 - y0) / 2 + r
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r
# _fillet: distance to the filler for the concave corner under the bowl, right of the stem
def _fillet(x: float, y: float) -> float:
    cx, cy = _P_STEM[2] + _P_JOIN_RADIUS, _P_BOWL[3] + _P_JOIN_RADIUS
    # box reaches 40px into the stem and bowl, so its edges never show as false creases at the surface
    box = max(_P_STEM[2] - 40 - x, x - cx, _P_BOWL[3] - 40 - y, y - cy)
    return max(box, _P_JOIN_RADIUS - math.hypot(x - cx, y - cy))
# _plain_p: distance to the bowl and stem alone (the fillet is only reliable near its own surface)
def _plain_p(x: float, y: float) -> float:
    return min(_rrect(x, y, _P_BOWL), _rrect(x, y, _P_STEM))
# _p: distance to the P including the fillet and channel
def _p(x: float, y: float) -> float:
    return max(min(_plain_p(x, y), _fillet(x, y)), -_rrect(x, y, _P_CHANNEL))
# _pane: distance to the inner pane
def _pane(x: float, y: float) -> float:
    return _rrect(x, y, _PANE)


# -- Shading helpers --
# _mix: linear blend of two rgb tuples
def _mix(a: tuple[float, ...], b: tuple[float, ...], t: float) -> tuple[float, ...]:
    return tuple(p + (q - p) * t for p, q in zip(a, b))
# _clamp01: clamp to [0, 1]
def _clamp01(value: float) -> float:
    return min(max(value, 0.0), 1.0)
# _lit: how much an edge faces the light, from -1 (away) to 1 (towards), via the distance gradient
def _lit(distance: Callable[[float, float], float], x: float, y: float) -> float:
    gx = distance(x + 1, y) - distance(x - 1, y)
    gy = distance(x, y + 1) - distance(x, y - 1)
    length = math.hypot(gx, gy) or 1.0
    return (gx * _LIGHT[0] + gy * _LIGHT[1]) / length
# _shadow_at: shadow strength at a point for a shape, before any masking
def _shadow_at(distance: Callable[[float, float], float], shadow: _Shadow, x: float, y: float) -> float:
    return _clamp01(0.5 - distance(x + _LIGHT[0] * shadow.offset, y + _LIGHT[1] * shadow.offset) / shadow.blur) * shadow.opacity
# _darken: scale a colour towards black by the given amount
def _darken(colour: tuple[float, ...], amount: float) -> tuple[float, ...]:
    return tuple(c * (1 - amount) for c in colour)
# _edge: apply an edge treatment to a fill colour at a given depth inside the shape
def _edge(
    colour: tuple[float, ...], style: _Edge, distance: Callable[[float, float], float], x: float, y: float
) -> tuple[float, ...]:
    d = distance(x, y)
    if d <= -30:
        return colour
    depth, lit = -d if d < 0 else 0.0, _lit(distance, x, y)
    white = (255.0, 255.0, 255.0)
    colour = _mix(colour, white, style.glow * math.exp(-depth / style.glow_width))
    colour = _mix(colour, white, style.specular * math.exp(-depth / style.specular_width) * max(lit, 0))
    return _mix(colour, style.rim_colour, style.rim * math.exp(-depth / style.rim_width) * max(-lit, 0))

# -- Rendering --
# _background: body colour and coverage at a pixel (flat colour plus glow, rounded square)
def _background(x: float, y: float) -> tuple[tuple[float, ...], float]:
    glow = _clamp01(1 - math.hypot(x - _GLOW_CENTRE[0], y - _GLOW_CENTRE[1]) / _GLOW_RADIUS) ** 2 * _GLOW_STRENGTH
    cx, cy, half, radius = _BODY
    body = _rrect(x, y, (cx - half, cy - half, cx + half, cy + half, radius))
    return tuple(c + glow for c in _BG_COLOUR), _clamp01(0.5 - body)
# _shade_glyph: composite shadows, the P and the pane over a background colour
def _shade_glyph(x: float, y: float, colour: tuple[float, ...]) -> tuple[float, ...]:
    # P shadow: nothing inside the silhouette, so the channel keeps the plain background colour
    shadow = _shadow_at(_plain_p, _P_SHADOW, x, y)
    shadow *= _clamp01(0.5 + min(_plain_p(x, y), _fillet(x, y)))
    colour = _darken(colour, shadow)

    # pane shadow: only on the channel floor (inside the channel, outside the pane)
    shadow = _shadow_at(_pane, _PANE_SHADOW, x, y)
    shadow *= _clamp01(0.5 - _rrect(x, y, _P_CHANNEL)) * _clamp01(0.5 + _pane(x, y))
    colour = _darken(colour, shadow)

    d = _p(x, y)
    cover = _clamp01(0.5 - d)
    if cover > 0:
        sheen = _P_SHEEN_STRENGTH * _clamp01(1 - (y - _P_BOWL[1]) / _P_SHEEN_REACH)
        fill = tuple(min(c + 255 * sheen, 255) for c in _P_COLOUR)
        colour = _mix(colour, _edge(fill, _P_EDGE, _p, x, y), _P_OPACITY * cover)

    cover = _clamp01(0.5 - _pane(x, y))
    if cover > 0:
        colour = _mix(colour, _edge(_PANE_COLOUR, _PANE_EDGE, _pane, x, y), _PANE_OPACITY * cover)
    return colour
# _render: full RGBA scanlines (each prefixed with the PNG filter byte)
def _render() -> bytes:
    noise = random.Random(0)  # fixed seed, so output is reproducible
    x0, y0, x1, y1 = _GLYPH_BOX
    rows = bytearray()
    for y in range(_SIZE):
        rows.append(0)
        for x in range(_SIZE):
            px, py = x + 0.5, y + 0.5
            colour, alpha = _background(px, py)
            if alpha > 0 and x0 <= x < x1 and y0 <= y < y1:
                colour = _shade_glyph(px, py, colour)
            # sub-level noise stops visible banding in the gradients
            rows += bytes((*(int(min(max(c + noise.random() - 0.5, 0), 255)) for c in colour), round(alpha * 255)))
    return bytes(rows)
# _png: wrap raw RGBA scanlines in a PNG container
def _png(raw: bytes) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack('>I', len(data)) + body + struct.pack('>I', zlib.crc32(body))

    header = struct.pack('>IIBBBBB', _SIZE, _SIZE, 8, 6, 0, 0, 0)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b'')


# _to_icns: write an .icns file for a png (needs the macOS sips and iconutil tools)
def _to_icns(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / 'icon.iconset'
        iconset.mkdir()
        for filename, size in _ICONSET_SIZES:
            subprocess.run(
                ['sips', '-s', 'format', 'png', '-z', str(size), str(size), str(source), '--out', str(iconset / filename)],
                check=True,
                capture_output=True,
            )
        subprocess.run(['iconutil', '-c', 'icns', str(iconset), '-o', str(destination)], check=True, capture_output=True)


# main: parse arguments and write the png and icns
def main() -> None:
    parser = argparse.ArgumentParser(description='Render the Pybed logo as a PNG and an .icns file.')
    parser.add_argument('--png', type=Path, default=Path('pybed-logo.png'), help='destination png (default: %(default)s)')
    parser.add_argument('--icns', type=Path, default=Path('pybed-logo.icns'), help='destination icns (default: %(default)s)')
    args = parser.parse_args()
    args.png.parent.mkdir(parents=True, exist_ok=True)
    args.png.write_bytes(_png(_render()))
    _to_icns(args.png, args.icns)
    print(f'wrote {str(args.png)!r} and {str(args.icns)!r}')

if __name__ == '__main__':
    main()
