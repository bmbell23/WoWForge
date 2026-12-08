#!/usr/bin/env python3
"""Check and zip every addon in addons/ into dist/<Name>-<version>.zip.

    python scripts/build_addons.py          # all addons
    python scripts/build_addons.py ForgeXP  # just one
"""
import sys
from pathlib import Path

from wowforge.services import addons

DIST = Path(__file__).resolve().parents[1] / "dist"


def main(names: list[str]) -> int:
    found = [a for a in addons.discover() if not names or a.name in names]
    if not found:
        print("no addons found", file=sys.stderr)
        return 1
    DIST.mkdir(exist_ok=True)
    failed = 0
    for a in found:
        try:
            data = addons.build_zip(a)
        except ValueError as e:
            print(f"FAIL {e}", file=sys.stderr)
            failed += 1
            continue
        (DIST / a.zip_name).write_bytes(data)
        print(f"ok   dist/{a.zip_name} ({len(data)} bytes)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
