#!/usr/bin/env python3
"""Part 1 of 4 of the tong greenhouse map (lib/greenhouses.py): one quarter of
its tiles, in file-name order, built side by side with the other parts so no
job runs out of time. Skipped when the whole map was built in one piece, or
when this part is built (GREENHOUSES_REBUILD=1 builds it again)."""
import os, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import greenhouses  # noqa: E402

if __name__ == "__main__":
    d = pathlib.Path("shapes/greenhouses")
    if (d / "tong.build.json").exists() and not os.environ.get("GREENHOUSES_REBUILD"):
        print("tong greenhouses: built in one piece already")
    elif (d / "tong_p1.build.json").exists() and not os.environ.get("GREENHOUSES_REBUILD") and "--force" not in sys.argv:
        print("tong greenhouses part 1: already built")
    else:
        greenhouses.build("tong", part=1, nparts=4)
        greenhouses.join("tong")
