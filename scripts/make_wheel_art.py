#!/usr/bin/env python3
"""Draw ForgeChatWheel's textures as 32-bit TGA (every WoW client reads TGA; no PIL needed).

    python3 scripts/make_wheel_art.py   # writes addons/ForgeChatWheel/Art/*.tga

disc.tga        the wheel: near-black charcoal glass with a bronze and gold rim (WoW UI tones)
hub.tga         the centre button
wedge<n>.tga    the highlight for one slot of an n-slot wheel, pointing up (the addon rotates it)
"""
import math
import struct
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "addons" / "ForgeChatWheel" / "Art"
# Neutral WoW UI tones: charcoal glass, bronze rim, Blizzard's UI gold (1, 0.82, 0).
NAVY, NAVY_EDGE = (14, 14, 16), (36, 32, 27)   # (names kept: the dark base and its lighter edge)
GOLD, BRONZE, AMBER = (255, 209, 0), (176, 128, 44), (214, 150, 24)


def tga(path, size, pixel):
    rows = []
    for y in range(size):  # TGA rows go bottom to top: the first row written is y = -1
        for x in range(size):
            r, g, b, a = pixel((x + 0.5) / size * 2 - 1, (y + 0.5) / size * 2 - 1)
            rows.append(struct.pack("BBBB", b, g, r, max(0, min(255, int(a * 255)))))
    head = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, size, size, 32, 8 | 0x20 * 0)
    path.write_bytes(head + b"".join(rows))


def smooth(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3 - 2 * t)


def mix(c1, c2, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


def disc(x, y):
    d = math.hypot(x, y)
    inside = 1 - smooth(0.97, 1.0, d)
    rim = smooth(0.925, 0.945, d) * (1 - smooth(0.96, 0.975, d))
    inner_rim = smooth(0.335, 0.345, d) * (1 - smooth(0.355, 0.365, d)) * 0.6
    base = mix(NAVY, NAVY_EDGE, d)
    c = mix(mix(base, BRONZE, rim), GOLD, inner_rim)
    return (*c, inside * (0.82 + 0.18 * max(rim, inner_rim)))


def hub(x, y):
    d = math.hypot(x, y)
    inside = 1 - smooth(0.94, 1.0, d)
    rim = smooth(0.86, 0.9, d) * 0.85
    c = mix(mix(NAVY_EDGE, NAVY, d), BRONZE, rim)
    return (*c, inside * 0.97)


def wedge(n):
    half = math.pi / n

    def px(x, y):
        d = math.hypot(x, y)
        off = abs(math.atan2(x, y))  # 0 = straight up
        side = 1.0 if n == 1 else 1 - smooth(half - 0.04, half - 0.005, off)
        ring = smooth(0.36, 0.40, d) * (1 - smooth(0.895, 0.91, d))
        a = side * ring * (0.45 + 0.45 * smooth(0.4, 0.9, d))
        edge = smooth(0.84, 0.89, d) * (1 - smooth(0.895, 0.91, d)) * side
        c = mix(AMBER, GOLD, edge)
        return (*c, max(a, edge * 0.95))
    return px


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    tga(OUT / "disc.tga", 256, disc)
    tga(OUT / "hub.tga", 128, hub)
    for n in range(1, 9):
        tga(OUT / f"wedge{n}.tga", 128, wedge(n))
    print("wrote", sorted(p.name for p in OUT.glob("*.tga")))
