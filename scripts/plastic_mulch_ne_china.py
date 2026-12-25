#!/usr/bin/env python3
"""Plastic-mulched farmland in Northeast China, every five years from 1985 to
2025 (Niu, Zhang, Zhang, Yan, Zhu and Feng 2025, PMF-NEChina-40D, Figshare
10.6084/m9.figshare.30636665; the data of their Scientific Data paper,
doi 10.1038/s41597-026-07400-2).

Asked 23 December (plastic in agriculture); the regional maps accepted 24
December, as no worldwide map of plastic mulch exists. The authors classified
Landsat and Sentinel-2 images on Google Earth Engine into maps of farmland
under plastic film for nine years (1985, 1990 ... 2025), in GeoTIFF tiles of
half a degree, pixels about 10 m. Every pixel the files mark is kept: 1 is
plastic-mulched farmland; the 1995 files also hold a few pixels coded 10 and
100, which the record does not explain, kept as a class of their own.

Each year is its own set of picture squares (lib/masktiles.py): at the deepest
zoom (14, about 10 m) one map pixel per source pixel; wider out a mark means
some mulch in that square, larger than the fields themselves.

The Figshare record states no licence; Scientific Data requires the data of
its papers to be openly reusable. A fixed release, built once;
PLASTIC_NECHINA_REBUILD=1 builds again. Writes
shapes/plastic_mulch_ne_china/<year>*.pmtiles and
shapes/plastic_mulch_ne_china/build.json and choices.json (the year chips).
"""
import json, os, pathlib, subprocess, sys, tempfile, time, urllib.request
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import buildtools as bt  # noqa: E402

OUT = pathlib.Path("shapes/plastic_mulch_ne_china")
STAMP = OUT / "build.json"
ARTICLE = "https://api.figshare.com/v2/articles/30636665"
MAXZOOM = int(os.environ.get("PLASTIC_NECHINA_MAXZOOM", "14"))
CLASSES = [(1, "#5B6F86", "plastic-mulched farmland"),
           (2, "#9A8F86", "pixel coded 10 in the 1995 files (not explained in the record)"),
           (3, "#6E5E52", "pixel coded 100 in the 1995 files (not explained in the record)")]
ATTR = "PMF-NEChina-40D, Niu et al. 2025 (Figshare 10.6084/m9.figshare.30636665)"


def write_choices(result):
    import masktiles
    (OUT / "choices.json").write_text(json.dumps({"choices": [
        masktiles.choice(y, OUT, r["files"], [c for c in CLASSES if any(l == c[2] for l in r["pixels"])] or CLASSES[:1])
        for y, r in sorted(result.items(), reverse=True)]}, indent=1))


def main():
    if "--choices-only" in sys.argv:
        write_choices(json.loads(STAMP.read_text())["years"])
        return
    if STAMP.exists() and not os.environ.get("PLASTIC_NECHINA_REBUILD") and "--force" not in sys.argv:
        print("NE China mulch: already built")
        return
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "rasterio", "pmtiles", "py7zr", "pillow", "numpy"], check=True)
    import numpy as np, py7zr
    import masktiles

    meta = json.loads(urllib.request.urlopen(urllib.request.Request(ARTICLE, headers=bt.UA), timeout=120).read())
    f = meta["files"][0]
    work = pathlib.Path(tempfile.mkdtemp())
    arc = bt.download(f["download_url"], work / f["name"])
    py7zr.SevenZipFile(arc).extractall(work / "x")
    years = sorted({p.parent.name for p in (work / "x").rglob("*.tif") if p.parent.name.isdigit()})

    def code_of(a):
        out = np.zeros(a.shape, np.uint8)
        out[a == 1] = 1
        out[a == 10] = 2
        out[a == 100] = 3
        return out

    OUT.mkdir(parents=True, exist_ok=True)
    result, t0 = {}, time.time()
    for y in years:
        sq = masktiles.Squares(MAXZOOM, CLASSES)
        tifs = sorted((work / "x").rglob(f"{y}/*.tif"))
        for p in tifs:
            sq.add(p, code_of)
        files, per_zoom = sq.write(OUT / y, ATTR, f"Plastic-mulched farmland, Northeast China, {y}")
        px = sq.counts
        result[y] = {"files": files, "source_tiles": len(tifs), "squares_per_zoom": per_zoom,
                     "pixels": {next(l for c, _, l in CLASSES if c == k): v for k, v in px.items()}}
        print(f"NE China mulch {y}: {len(tifs)} files, {px}, {files}, {time.time() - t0:.0f} s", flush=True)
    write_choices(result)
    STAMP.write_text(json.dumps({
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": f["download_url"], "file": f["name"],
        "doi": "10.6084/m9.figshare.30636665", "paper": "10.1038/s41597-026-07400-2", "maxzoom": MAXZOOM,
        "classes": [{"code": c, "colour": h, "label": l} for c, h, l in CLASSES],
        "years": result,
        "about_wider_zooms": "Below the deepest zoom each map pixel shows the highest class of the 2 x 2 pixels under it, so marks stand for some mulch there and look larger than the fields.",
    }, indent=1))


if __name__ == "__main__":
    main()
