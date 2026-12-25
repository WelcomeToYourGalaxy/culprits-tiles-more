#!/usr/bin/env python3
"""Plastic-covered greenhouses worldwide: see lib/greenhouses.py (tong). A fixed
release, built once; GREENHOUSES_REBUILD=1 builds again. Writes
shapes/greenhouses/tong*.pmtiles, tong.choices.json and tong.build.json."""
import os, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import greenhouses  # noqa: E402

if __name__ == "__main__":
    if pathlib.Path("shapes/greenhouses/tong.build.json").exists() and not os.environ.get("GREENHOUSES_REBUILD") and "--force" not in sys.argv:
        print("tong greenhouses: already built")
    else:
        greenhouses.build("tong")
