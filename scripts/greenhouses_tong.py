#!/usr/bin/env python3
"""Plastic-covered greenhouses worldwide (tong; lib/greenhouses.py). The map is
built in four parts side by side (greenhouses_tong_1 to _4); this job only
writes the chip that lists every part built so far
(shapes/greenhouses/tong.choices.json), unless the whole map was already built
in one piece."""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import greenhouses  # noqa: E402

if __name__ == "__main__":
    if pathlib.Path("shapes/greenhouses/tong.build.json").exists():
        print("tong greenhouses: built in one piece")
    else:
        greenhouses.join("tong")
