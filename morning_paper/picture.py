"""Draws the front-page picture for the day's weather, so no outside photo is ever needed."""
import math
import struct
import zlib
from functools import lru_cache

KINDS = {"clear": "Sun over the city.", "cloud": "Clouds over the city.", "rain": "Rain over the city.", "snow": "Snow over the city."}
TOWERS = [(0, .60), (50, .48), (95, .66), (150, .38), (190, .55), (250, .70), (330, .62), (385, .44), (430, .58), (480, .33), (520, .52), (585, .64)]


def _sky(kind, x, y):
    if kind == "clear":
        d = math.hypot(x - 300, y - 240)
        return .02 if d < 78 else min(.62, .10 + d / 760 + (.10 if int(math.atan2(y - 240, x - 300) * 14) % 2 else 0))
    cloud = .34 + .16 * math.sin(x * .021 + 2 * math.sin(y * .017)) + .10 * math.sin(y * .06 + x * .008)
    if kind == "rain":
        return .78 if (x + y // 3) % 34 < 4 and (y + (x + y // 3) // 34 * 37) % 60 < 38 else cloud + .08
    if kind == "snow":
        cx, cy = x // 32, y // 32
        fx, fy = cx * 32 + 8 + (cx * 7 + cy * 13) % 17, cy * 32 + 8 + (cx * 11 + cy * 5) % 17
        return 0 if math.hypot(x - fx, y - fy) < 6 else cloud + .14
    return cloud


def _tone(kind, x, y):
    if y > 344:
        return .45 + .3 * math.sin(y * .55 + math.sin(x * .03) * 2)
    if y > [top for left, top in TOWERS if left <= x][-1] * 400:
        return .28 if (x // 9) % 3 == 1 and (y // 11) % 3 == 1 and (x * 7 + y // 11) % 5 else .93
    return _sky(kind, x, y)


@lru_cache(maxsize=8)
def png(kind, width=640, height=400, cell=5):
    """A halftone picture: dark areas get bigger dots, as in old newsprint."""
    rows, root = bytearray(), math.sqrt(2)
    for y in range(height):
        rows.append(0)
        for x in range(width):
            u, v = (x + y) / root, (x - y) / root
            cu, cv = (math.floor(u / cell) + .5) * cell, (math.floor(v / cell) + .5) * cell
            cx, cy = min(639, max(0, int((cu + cv) / root))), min(399, max(0, int((cu - cv) / root)))
            radius = math.sqrt(max(0, _tone(kind, cx, cy)) / math.pi) * cell * 1.12
            rows.append(int(244 - 216 * min(1, max(0, radius - math.hypot(u - cu, v - cv) + .5))))

    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 6)) + chunk(b"IEND", b""))
