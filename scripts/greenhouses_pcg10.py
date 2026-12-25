#!/usr/bin/env python3
"""Plastic-covered greenhouses worldwide (pcg10; lib/greenhouses.py). The map is
built in four parts side by side (greenhouses_pcg10_1 to _4); this job only
writes the chip that lists every part built so far
(shapes/greenhouses/pcg10.choices.json), unless the whole map was already built
in one piece."""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import greenhouses  # noqa: E402

if __name__ == "__main__":
    if pathlib.Path("shapes/greenhouses/pcg10.build.json").exists():
        print("pcg10 greenhouses: built in one piece")
    else:
        greenhouses.join("pcg10")
