"""The two worldwide maps of plastic-covered greenhouses, made into picture
squares (round 231, asked 23-24 December; shared by greenhouses_tong.py and
greenhouses_pcg10.py, each its own job so each has its own time).

Tong et al. 2024, "Global area boom for greenhouse cultivation revealed by
satellite mapping", Nature Food 5: 513-523: greenhouses in 2019 from
PlanetScope images at about 3 m, 2,673 GeoTIFF tiles (1 = greenhouse),
Zenodo 10.5281/zenodo.10907151, CC BY 4.0 on the record (the paper asks that
use be non-commercial and credit Planet Labs).

Niu et al. 2025, "Global-PCG-10: a 10 m global map of plastic-covered
greenhouses derived from Sentinel-2 in 2020", Earth System Science Data 17:
5065: 1,639 GeoTIFF tiles of one degree (1 = greenhouse), Figshare
10.6084/m9.figshare.27731148, with its cropland and greenhouse area table.

Both zips are downloaded whole and read one tile at a time, so the disk never
holds more than one unpacked tile (Global-PCG-10 unpacks to about 200 GB).
Every greenhouse pixel is kept; at the deepest zoom (13) each map pixel is
about 15 to 19 m, so a greenhouse shows at least that size; wider out a mark
means some greenhouse in that square (lib/masktiles.py).
"""
import json, pathlib, subprocess, sys, tempfile, time, urllib.request, zipfile
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import buildtools as bt  # noqa: E402

SOURCES = {
    "tong": {"title": "Greenhouses, 2019, from 3 m PlanetScope images (Tong et al. 2024)",
             "colour": "#7C8A96", "year": "2019",
             "attr": "Tong et al. 2024, Nature Food; Zenodo 10.5281/zenodo.10907151 (CC BY 4.0); imagery Planet Labs",
             "record": "https://zenodo.org/api/records/10907151"},
    "pcg10": {"title": "Greenhouses, 2020, from 10 m Sentinel-2 images (Global-PCG-10, Niu et al. 2025)",
              "colour": "#5B6F86", "year": "2020",
              "attr": "Global-PCG-10, Niu et al. 2025, ESSD; Figshare 10.6084/m9.figshare.27731148",
              "record": "https://api.figshare.com/v2/articles/27731148"},
}
MAXZOOM = 13


def build(which, out_dir="shapes/greenhouses", budget_min=150, part=None, nparts=None):
    """part/nparts: build only that share of the tiles (in file-name order), as
    its own files, so a map too big for one job's time is made by several jobs
    side by side; join() then lists every part's files in one chip."""
    s = SOURCES[which]
    out = pathlib.Path(out_dir)
    tag = which if part is None else f"{which}_p{part}"
    stamp = out / f"{tag}.build.json"
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "rasterio", "pmtiles", "pillow", "numpy", "openpyxl"], check=True)
    import numpy as np
    import masktiles
    meta = json.loads(urllib.request.urlopen(urllib.request.Request(s["record"], headers=bt.UA), timeout=120).read())
    if which == "tong":
        f = meta["files"][0]
        url, name = f["links"]["self"], f["key"]
        extra = []
    else:
        f = next(x for x in meta["files"] if x["name"].startswith("Global_PCG_10"))
        url, name = f["download_url"], f["name"]
        extra = [x for x in meta["files"] if x["name"].lower().endswith(".xlsx")]
    work = pathlib.Path(tempfile.mkdtemp())
    t0 = time.time()
    arc = bt.download(url, work / name, timeout=3600)
    print(f"{which}: downloaded {arc.stat().st_size / 1e6:.0f} MB in {time.time() - t0:.0f} s", flush=True)
    classes = [(1, s["colour"], "greenhouse (plastic-covered), anywhere under the map pixel")]
    sq = masktiles.Squares(MAXZOOM, classes)
    z = zipfile.ZipFile(arc)
    tifs = sorted((i for i in z.infolist() if i.filename.lower().endswith((".tif", ".tiff"))), key=lambda i: i.filename)
    if part is not None:
        k0, k1 = (part - 1) * len(tifs) // nparts, part * len(tifs) // nparts
        tifs = tifs[k0:k1]
        print(f"{tag}: tiles {k0 + 1} to {k1} in file-name order", flush=True)
    done = 0
    for i in tifs:
        if time.time() - t0 > budget_min * 60:
            raise SystemExit(f"{which}: out of time after {done} of {len(tifs)} tiles; nothing written")
        p = work / "t.tif"
        with z.open(i) as src, open(p, "wb") as dst:
            while True:
                b = src.read(1 << 22)
                if not b:
                    break
                dst.write(b)
        sq.add(p, lambda a: (a == 1).astype(np.uint8))
        p.unlink()
        done += 1
        if done % 100 == 0:
            print(f"  {which}: {done}/{len(tifs)} tiles, {len(sq.tiles):,} squares, {time.time() - t0:.0f} s", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    files, per_zoom = sq.write(out / tag, s["attr"], s["title"])
    table = None
    for x in (extra if part in (None, 1) else []):  # Global-PCG-10's own area table, kept whole beside the squares
        dest = out / f"{which}_areas.xlsx"
        bt.download(x["download_url"], dest)
        table = dest.name
    if part is None:
        (out / f"{which}.choices.json").write_text(json.dumps({"choices": [masktiles.choice(s["year"], out, files, classes)]}, indent=1))
    px = sq.counts.get(1, 0)
    stamp.write_text(json.dumps({
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": url, "file": name,
        "tiles_read": done, "part": part, "parts": nparts, "greenhouse_pixels": px, "maxzoom": MAXZOOM, "files": files, "squares_per_zoom": per_zoom,
        "area_table": table,
        "about": "Every greenhouse pixel kept; at zoom 13 a map pixel is about 15 to 19 m; wider out a mark means some greenhouse in that square.",
    }, indent=1))
    print(f"{which}: {done} tiles, {px:,} greenhouse pixels, {files}, {time.time() - t0:.0f} s")


def join(which, out_dir="shapes/greenhouses"):
    """One chip listing the files of every part built so far (each part's build
    file lists its own); says how many parts are in."""
    import masktiles
    out = pathlib.Path(out_dir)
    s = SOURCES[which]
    parts = sorted(out.glob(f"{which}_p*.build.json"), key=lambda p: int(p.stem.split("_p")[1].split(".")[0]))
    if not parts:
        print(f"{which}: no parts built yet")
        return
    files, n = [], None
    for p in parts:
        b = json.loads(p.read_text())
        files += b["files"]
        n = b.get("parts")
    classes = [(1, s["colour"], "greenhouse (plastic-covered), anywhere under the map pixel")]
    label = s["year"] + ("" if len(parts) == n else f" ({len(parts)} of {n} parts built so far)")
    (out / f"{which}.choices.json").write_text(json.dumps({"choices": [masktiles.choice(label, out, files, classes)]}, indent=1))
    print(f"{which}: chip lists {len(files)} files from {len(parts)} of {n} parts")
