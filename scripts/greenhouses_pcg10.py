#!/usr/bin/env python3
"""Plastic-covered greenhouses worldwide: see lib/greenhouses.py (pcg10). A fixed
release, built once; GREENHOUSES_REBUILD=1 builds again. Writes
shapes/greenhouses/pcg10*.pmtiles, pcg10.choices.json and pcg10.build.json."""
import os, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import greenhouses  # noqa: E402

if __name__ == "__main__":
    if pathlib.Path("shapes/greenhouses/pcg10.build.json").exists() and not os.environ.get("GREENHOUSES_REBUILD") and "--force" not in sys.argv:
        print("pcg10 greenhouses: already built")
    else:
        greenhouses.build("pcg10")
