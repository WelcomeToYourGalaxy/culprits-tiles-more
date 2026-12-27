#!/usr/bin/env python3
"""Indigenous Peoples' and community lands under high pressure from industrial
development, land by land: the map's own overlay of LandMark's lands on the
development potential maps Kennedy, Fariss et al. 2023 used.

Asked 24 December ("yes" to the overlay offered after round 230). Kennedy,
Fariss et al. (One Earth 2023) withhold their map of Indigenous Peoples'
lands, so their own result can only be shown by country (rows ipl_*). This
build repeats their pressure step on LandMark's lands instead, and is labelled
as the map's own overlay, not the authors' result.

Inputs, all published:
- LandMark's lands (Indigenous Lands, Community Lands and Indicative areas;
  352,884 outlines, CC BY-SA 4.0 under LandMark's terms), read from Global
  Forest Watch's copy (landmark_ip_lc_and_indicative_poly, newest version)
  outlines simplified to about 200 m (finer than the 1 km
  maps they are laid on), read through its query service 1,000 at a time
  (it is not offered as a download).
- Oakleaf et al. 2019's development potential indices (Figshare collection
  10.6084/m9.figshare.c.4249532, CC0): the class files (1 very low to 6 very
  high, each sector's index split at its 10th, 25th, 50th, 75th and 90th
  percentiles), 1 km, for 13 kinds of development in five groups:
  agriculture (crops, biofuels), mining (coal, metallic, non-metallic),
  oil and gas (conventional and unconventional oil and gas), renewable energy
  (concentrated solar, solar panels, wind, hydropower).

Method, as Kennedy, Fariss et al. describe it: each 1 km cell takes the
highest class of any index; classes 5 and 6 (above the 75th percentile) are
high development pressure; the group with the most high-pressure cells in a
land is its main driver. For each land: its cells (cells touched by the
outline, so small lands still count), the cells under high pressure and
their share, the cells under high pressure from each group (a cell can count
for more than one), and the main driver.
Not included: the paper's urban expansion index, which its authors made
themselves and did not publish, and its conversion threat score (it needs
condition classes the paper does not give the cut-offs for).

A fixed set of inputs, built once (LANDMARK_PRESSURE_REBUILD=1 to rebuild,
for example after LandMark adds lands). Writes
indigenous/landmark_pressure.pmtiles (layer "lands"),
indigenous/landmark_pressure_countries.json and
indigenous/landmark_pressure.build.json.
"""
import csv, json, os, pathlib, subprocess, sys, tempfile, time, urllib.parse, urllib.request
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import buildtools as bt  # noqa: E402

OUT = pathlib.Path("indigenous")
PM = OUT / "landmark_pressure.pmtiles"
STAMP = OUT / "landmark_pressure.build.json"
API = "https://data-api.globalforestwatch.org"
KEY = "2d60cd88-8348-4c0f-a6d5-bd9adb585a8c"   # the data API key the other GFW builds use
DS = "landmark_ip_lc_and_indicative_poly"
DPIS = {  # Figshare article -> (code, group)
    7151069: ("Crop", "agriculture"), 7151066: ("Bio", "agriculture"),
    7151075: ("Coal", "mining"), 7151081: ("MM", "mining"), 7151090: ("NMM", "mining"),
    7151072: ("CO", "oil and gas"), 7151078: ("CG", "oil and gas"), 7151099: ("UO", "oil and gas"), 7151093: ("UG", "oil and gas"),
    7151063: ("CSP", "renewable energy"), 7151084: ("PV", "renewable energy"), 7151096: ("Wind", "renewable energy"), 7151087: ("Hydro", "renewable energy"),
}
GROUPS = ["agriculture", "mining", "oil and gas", "renewable energy"]
KEEP = ["name", "identity", "category", "layer", "form_rec", "doc_status", "country", "iso_code", "landmark_id", "area_gis", "more_info"]
SKIP = {"geom", "geom_wm", "gfw_geojson", "gfw_bbox", "gfw_geostore_id", "created_on", "updated_on", "g"}
# Raised when the way the lands are read changes, so the fixed build is made
# again once. 2 (25 December): lands whose outline is too large for one answer
# are read square by square (China's two indicative collective rural lands).
REV = 2


def get_json(url):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=bt.UA), timeout=300).read())


def outline_in_pieces(ver, fid, step=2.5):
    """A land whose whole outline is too large for Global Forest Watch to send
    in one answer (25 December: China's "Indicative Collective Rural Land",
    grassland and cropland, about 680,000 and 760,000 corners each), read one
    square of the map at a time and joined again. Nothing is redrawn: every
    corner is the service's own. Returns the outline as GeoJSON text, or None."""
    import shapely
    q = lambda sql: get_json(f"{API}/dataset/{DS}/{ver}/query/json?" + urllib.parse.urlencode({"sql": sql, "x-api-key": KEY}))["data"]
    try:
        b = q(f"SELECT ST_XMin(geom) x0, ST_YMin(geom) y0, ST_XMax(geom) x1, ST_YMax(geom) y1 FROM data WHERE gfw_fid = {fid}")[0]
    except Exception as e:
        print(f"  land {fid}: its extent could not be read ({e})", flush=True)
        return None
    if b.get("x0") is None:
        return None
    todo, parts = [], []
    x = b["x0"]
    while x < b["x1"]:
        y = b["y0"]
        while y < b["y1"]:
            todo.append((x, y, min(x + step, b["x1"]), min(y + step, b["y1"])))
            y += step
        x += step
    while todo:
        x0, y0, x1, y1 = todo.pop()
        sql = (f"SELECT ST_AsGeoJSON(ST_Intersection(geom, ST_MakeEnvelope({x0},{y0},{x1},{y1},4326))) AS g "
               f"FROM data WHERE gfw_fid = {fid}")
        err = None
        for attempt in range(3):
            try:
                g = q(sql)[0]["g"]
                break
            except Exception as e:
                err = e
                time.sleep(3)
        else:
            if x1 - x0 < 0.05:
                print(f"  land {fid}: the square at {x0:.3f}, {y0:.3f} could not be read ({err})", flush=True)
                return None
            xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
            todo += [(x0, y0, xm, ym), (xm, y0, x1, ym), (x0, ym, xm, y1), (xm, ym, x1, y1)]
            continue
        if g:
            geom = shapely.from_geojson(g)
            parts += [p for p in (geom.geoms if hasattr(geom, "geoms") else [geom])
                      if p.geom_type in ("Polygon", "MultiPolygon") and not p.is_empty]
    if not parts:
        return None
    return shapely.to_geojson(shapely.union_all([shapely.make_valid(p) for p in parts]))


def main():
    try:
        rev = json.loads(STAMP.read_text()).get("rev", 1)
    except Exception:
        rev = 0
    if PM.exists() and rev >= REV and not os.environ.get("LANDMARK_PRESSURE_REBUILD") and "--force" not in sys.argv:
        print("LandMark pressure: already built")
        return
    bt.tools(gdal=False)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "rasterio", "shapely", "pyproj", "remotezip", "numpy"], check=True)
    import numpy as np, rasterio, shapely
    from rasterio import features
    from rasterio.windows import from_bounds, Window
    from pyproj import Transformer
    from remotezip import RemoteZip

    work = pathlib.Path(tempfile.mkdtemp())
    t0 = time.time()
    # 1. The development potential classes: only the class file of each zip is read.
    maxc = drv = grid = None
    for art, (code, group) in DPIS.items():
        f = get_json(f"https://api.figshare.com/v2/articles/{art}")["files"][0]
        with RemoteZip(f["download_url"]) as z:
            m = next(n for n in z.namelist() if n.endswith("_DPI_Classes.tif"))
            z.extract(m, work)
        with rasterio.open(work / m) as r:
            a = r.read(1)
            if grid is None:
                grid = {"transform": r.transform, "crs": r.crs, "shape": a.shape}
                maxc = np.zeros(a.shape, np.uint8)
                drv = np.zeros(a.shape, np.uint8)   # bit k set: group k has class 5 or 6 here
            assert a.shape == grid["shape"] and r.transform == grid["transform"], f"{code}: grid differs"
        np.maximum(maxc, a, out=maxc)
        drv |= ((a >= 5).astype(np.uint8) << GROUPS.index(group))
        del a
        (work / m).unlink()
        print(f"  {code} ({group}) read, {time.time() - t0:.0f} s", flush=True)
    high = maxc >= 5
    print(f"LandMark pressure: {int(high.sum()):,} high-pressure cells worldwide", flush=True)

    # 2. LandMark's lands, every field, outlines simplified to about 200 m.
    vers = get_json(f"{API}/dataset/{DS}")["data"]["versions"]
    ver = sorted(vers)[-1]
    fields = [x["name"] for x in get_json(f"{API}/dataset/{DS}/{ver}/fields?x-api-key={KEY}")["data"] if x["name"] not in SKIP]
    # Global Forest Watch does not offer this dataset as a download, but answers
    # queries; the lands are read in the order of gfw_fid, 1,000 at a time (4,000
    # with every field timed out at its gateway, 25 December), fewer if a page
    # times out, back up after a good page.
    raw = work / "lands.jsonl"
    last, got, size, fails = -1, 0, 1000, 0
    with raw.open("w") as out:
        while True:
            sql = ("SELECT gfw_fid, " + ", ".join(x for x in fields if x != "gfw_fid") +
                   f", ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 0.002)) AS g FROM data WHERE gfw_fid > {last} ORDER BY gfw_fid LIMIT {size}")
            try:
                rows = get_json(f"{API}/dataset/{DS}/{ver}/query/json?" + urllib.parse.urlencode({"sql": sql, "x-api-key": KEY}))["data"]
            except Exception as e:
                fails += 1
                print(f"  page of {size} after gfw_fid {last} failed ({e})", flush=True)
                if fails > 60:
                    raise SystemExit("LandMark pressure: Global Forest Watch stopped answering")
                if size > 1:
                    size = max(1, size // 4)
                    time.sleep(5)
                    continue
                # One land the service cannot simplify (25 December: the land after
                # gfw_fid 352812): read it with its full outline, or failing that
                # its fields alone, kept with no outline and counted as such.
                q = lambda sel: get_json(f"{API}/dataset/{DS}/{ver}/query/json?" + urllib.parse.urlencode({"sql": f"SELECT gfw_fid, {sel} FROM data WHERE gfw_fid > {last} ORDER BY gfw_fid LIMIT 1", "x-api-key": KEY}))["data"]
                attrs = ", ".join(x for x in fields if x != "gfw_fid")
                rows = None
                for sel in (attrs + ", ST_AsGeoJSON(ST_MakeValid(geom)) AS g", attrs + ", ST_AsGeoJSON(geom) AS g", attrs):
                    try:
                        rows = q(sel)
                        break
                    except Exception as e2:
                        print(f"  single land after {last}: {e2}", flush=True)
                if rows is None:
                    raise SystemExit(f"LandMark pressure: the land after gfw_fid {last} cannot be read at all")
                for r in rows:
                    r.setdefault("g", None)
                    out.write(json.dumps(r, ensure_ascii=False) + "\n")
                got += len(rows)
                if rows:
                    last = rows[-1]["gfw_fid"]
                else:
                    break
                size, fails = 1000, 0
                continue
            if not rows:
                break
            for r in rows:
                out.write(json.dumps(r, ensure_ascii=False) + "\n")
            got += len(rows)
            last = rows[-1]["gfw_fid"]
            size = min(1000, size * 2)
            if got // 20000 != (got - len(rows)) // 20000:
                print(f"  {got:,} lands read, {time.time() - t0:.0f} s", flush=True)
    print(f"LandMark {ver}: {got:,} lands read, {time.time() - t0:.0f} s", flush=True)

    to_moll = Transformer.from_crs("EPSG:4326", grid["crs"], always_xy=True)
    H, W = grid["shape"]
    lines = work / "lands.geojsonl"
    csv.field_size_limit(1 << 30)
    n = skipped = 0
    no_outline = []
    in_pieces = []
    by_country = {}
    with open(raw, encoding="utf-8") as f, lines.open("w") as w:
        for line in f:
            r = json.loads(line)
            g = r.pop("g", None)
            if not g:
                g = outline_in_pieces(ver, r["gfw_fid"])
                if g:
                    in_pieces.append(r["gfw_fid"])
                    print(f"  land {r['gfw_fid']} ({r.get('name')}): outline read square by square, {time.time() - t0:.0f} s", flush=True)
            if not g:
                skipped += 1
                no_outline.append(r)
                continue
            geom = shapely.from_geojson(g)
            if geom.is_empty:
                skipped += 1
                continue
            mg = shapely.transform(geom, lambda xy: np.column_stack(to_moll.transform(xy[:, 0], xy[:, 1])))
            minx, miny, maxx, maxy = mg.bounds
            win = from_bounds(minx, miny, maxx, maxy, grid["transform"])
            c0, r0 = max(0, int(np.floor(win.col_off))), max(0, int(np.floor(win.row_off)))
            c1, r1 = min(W, int(np.ceil(win.col_off + win.width)) + 1), min(H, int(np.ceil(win.row_off + win.height)) + 1)
            cells = hi = 0
            by_group = [0] * len(GROUPS)
            if c1 > c0 and r1 > r0:
                tr = rasterio.windows.transform(Window(c0, r0, c1 - c0, r1 - r0), grid["transform"])
                inside = features.geometry_mask([mg], (r1 - r0, c1 - c0), tr, invert=True, all_touched=True)
                cells = int(inside.sum())
                hi = int((high[r0:r1, c0:c1] & inside).sum())
                d = drv[r0:r1, c0:c1][inside]
                by_group = [int(((d >> k) & 1).sum()) for k in range(len(GROUPS))]
            # The squares carry the land's name, who holds it, its kind, country,
            # LandMark's record number and link, and the measures; with every
            # LandMark field they came to 861 MB (25 December), past what one
            # file may hold. Every field stays on the map's own LandMark row.
            p = {k: r[k] for k in KEEP if r.get(k) not in (None, "")}
            p["1 km cells in the land"] = cells
            p["cells under high development pressure"] = hi
            if cells:
                p["share under high development pressure, %"] = round(100 * hi / cells, 1)
            for k, gname in enumerate(GROUPS):
                if by_group[k]:
                    p[f"cells under high pressure from {gname}"] = by_group[k]
            if hi:
                top = max(by_group)
                p["main driver"] = " and ".join(GROUPS[k] for k in range(len(GROUPS)) if by_group[k] == top)
            w.write(json.dumps({"type": "Feature", "properties": p, "geometry": json.loads(shapely.to_geojson(geom))}, ensure_ascii=False) + "\n")
            c = by_country.setdefault(r.get("iso_code") or "", {"lands": 0, "cells": 0, "high": 0})
            c["lands"] += 1; c["cells"] += cells; c["high"] += hi
            n += 1
            if n % 20000 == 0:
                print(f"  {n:,} lands, {time.time() - t0:.0f} s", flush=True)
    print(f"LandMark pressure: {n:,} lands measured, {skipped} without an outline, {time.time() - t0:.0f} s", flush=True)
    OUT.mkdir(exist_ok=True)
    z, size = bt.tile(lines, PM, "lands", maxzoom=10, min_maxzoom=4, extend=False)
    countries = {k: {"lands": v["lands"], "cells_in_lands": v["cells"], "cells_under_high_pressure": v["high"],
                     "percent_under_high_pressure": round(100 * v["high"] / v["cells"], 1) if v["cells"] else None}
                 for k, v in by_country.items() if k}
    (OUT / "landmark_pressure_no_outline.json").write_text(json.dumps(no_outline, ensure_ascii=False, indent=0))
    (OUT / "landmark_pressure_countries.json").write_text(json.dumps(countries, separators=(",", ":")))
    STAMP.write_text(json.dumps({
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rev": REV, "landmark_version": ver, "lands": n,
        "outlines_read_square_by_square": in_pieces,
        "without_outline": skipped, "maxzoom": z, "bytes": size,
        "indices": {v[0]: f"https://doi.org/10.6084/m9.figshare.{k}" for k, v in DPIS.items()},
        "method": "max class over 13 Oakleaf et al. 2019 indices; classes 5-6 = high pressure (Kennedy, Fariss et al. 2023); cells touched by each outline; urban index and conversion threat not included",
    }, indent=1))
    print(f"LandMark pressure: done, zoom {z}, {size / 1e6:.0f} MB, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
