#!/usr/bin/env python3
"""Draw ForgeChatWheel's textures as 32-bit TGA (every WoW client reads TGA; no PIL needed).

    python3 scripts/make_wheel_art.py   # writes addons/ForgeChatWheel/Art/*.tga

disc.tga        256px  the wheel's fill: near-black charcoal glass (a smooth gradient, so 256 is plenty)
rim.tga         1024px the gold outer rim only, mostly transparent (drawn at full size so it stays crisp)
hub.tga         256px  the centre button
wedge<n>.tga    512px  the highlight for one slot of an n-slot wheel (n = 1..12), pointing up
                       (the addon rotates it)
Every edge is antialiased with a ~1.5px smoothstep at the file's own resolution.
"""
import math
import struct
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "addons" / "ForgeChatWheel" / "Art"
# Neutral WoW UI tones: charcoal glass, bronze rim, Blizzard's UI gold (1, 0.82, 0).
NAVY, NAVY_EDGE = (14, 14, 16), (36, 32, 27)   # (names kept: the dark base and its lighter edge)
GOLD, BRONZE, AMBER = (198, 152, 78), (112, 76, 38), (150, 100, 44)  # antique gold and brown (#17: "too yellow")


def tga(path, size, pixel, live=None):
    """Write a size x size 32-bit TGA. `live(d)` (optional) says whether a pixel at normalized radius d
    can be non-transparent; the rest are written as zeros without calling `pixel`."""
    zero = bytes(4)
    rows = bytearray()
    for y in range(size):  # TGA rows go bottom to top: the first row written is y = -1
        ny = (y + 0.5) / size * 2 - 1
        for x in range(size):
            nx = (x + 0.5) / size * 2 - 1
            if live is not None and not live(math.hypot(nx, ny)):
                rows += zero
                continue
            r, g, b, a = pixel(nx, ny)
            rows += struct.pack("BBBB", b, g, r, max(0, min(255, int(a * 255))))
    head = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, size, size, 32, 8 | 0x20 * 0)
    path.write_bytes(head + bytes(rows))


def smooth(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3 - 2 * t)


def aa(size):
    """Half-width, in normalized radius, of a ~1.5px antialiased edge at this resolution."""
    return 1.5 * (2.0 / size) / 2


def mix(c1, c2, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


DISC_SIZE, RIM_SIZE, HUB_SIZE, WEDGE_SIZE = 256, 1024, 256, 512
RIM_IN, RIM_OUT = 0.925, 0.975   # the gold rim's inner and outer radius (1 = the texture's edge)


def disc(x, y):
    """The fill only. Its edge stops under the rim, which hides it."""
    d = math.hypot(x, y)
    inside = 1 - smooth(0.94, 0.965, d)
    return (*mix(NAVY, NAVY_EDGE, d), inside * 0.82)


def rim(x, y):
    """Only the gold ring, bronze at its outer edge; everything else is transparent."""
    d = math.hypot(x, y)
    w = aa(RIM_SIZE)
    a = smooth(RIM_IN - w, RIM_IN + w, d) * (1 - smooth(RIM_OUT - w, RIM_OUT + w, d))
    t = max(0.0, min(1.0, (d - RIM_IN) / (RIM_OUT - RIM_IN)))
    return (*mix(GOLD, BRONZE, t), a)


def hub(x, y):
    d = math.hypot(x, y)
    w = aa(HUB_SIZE)
    inside = 1 - smooth(0.97 - w, 0.97 + w, d)
    rim_ = smooth(0.86, 0.9, d) * 0.85
    c = mix(mix(NAVY_EDGE, NAVY, d), BRONZE, rim_)
    return (*c, inside * 0.97)


def wedge(n):
    half = math.pi / n
    w = aa(WEDGE_SIZE)

    def px(x, y):
        d = math.hypot(x, y)
        off = abs(math.atan2(x, y))  # 0 = straight up
        side = 1.0 if n == 1 else 1 - smooth(half - 0.04, half - 0.005, off)
        outer = 1 - smooth(0.9 - w, 0.9 + w, d)
        ring = smooth(0.36, 0.40, d) * outer
        a = side * ring * (0.45 + 0.45 * smooth(0.4, 0.9, d))
        edge = smooth(0.84, 0.89, d) * outer * side
        c = mix(AMBER, GOLD, edge)
        return (*c, max(a, edge * 0.95))
    return px


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    tga(OUT / "disc.tga", DISC_SIZE, disc)
    tga(OUT / "rim.tga", RIM_SIZE, rim, live=lambda d: RIM_IN - 0.01 < d < RIM_OUT + 0.01)
    tga(OUT / "hub.tga", HUB_SIZE, hub)
    for n in range(1, 13):
        tga(OUT / f"wedge{n}.tga", WEDGE_SIZE, wedge(n), live=lambda d: 0.35 < d < 0.92)
    print("wrote", sorted(p.name for p in OUT.glob("*.tga")))
