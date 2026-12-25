#!/usr/bin/env python3
"""Water stress, drought risk and river flood risk, province by province, now
and in 2030, 2050 and 2080 (WRI Aqueduct 4.0 rankings; Kuzma et al. 2023;
CC BY 4.0).

Asked 23 December (water shortage), province level agreed 24 December. WRI's
rankings file gives, for 3,297 provinces (GADM level 1), water stress and
drought risk under every weighting (all water use, homes, industry,
irrigation, livestock, unweighted) and river flood risk by population, and
water stress in 2030, 2050 and 2080 under WRI's optimistic, business-as-usual
and pessimistic futures. Every figure is kept: WRI's label and its score.

The province outlines are WRI's own: Aqueduct 4.0's full download
(aqueduct-4-0-water-risk-data.zip, CC BY 4.0) cuts the world into 68,506
pieces, each a river sub-basin within one province, carrying that province's
GADM code; the pieces of each province are joined back into one outline
here. GADM's own files are not redistributed.

A fixed release, built once; AQUEDUCT_PROVINCES_REBUILD=1 builds again.
Writes water/aqueduct40_provinces.pmtiles (layer "provinces") and
water/aqueduct40_provinces.build.json.
"""
import collections, io, json, os, pathlib, sys, tempfile, time, zipfile
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import buildtools as bt  # noqa: E402

OUT = pathlib.Path("water/aqueduct40_provinces.pmtiles")
STAMP = OUT.with_suffix(".build.json")
RANKINGS = "https://files.wri.org/aqueduct/aqueduct-4-0-country-rankings.zip"
RISK = "https://files.wri.org/aqueduct/aqueduct-4-0-water-risk-data.zip"
LAB = {"bws": "water stress", "drr": "drought risk", "rfr": "river flood risk"}
W = {"Tot": "all water use", "Dom": "homes", "Ind": "industry", "Irr": "irrigation", "Liv": "livestock", "One": "unweighted", "Pop": "by population"}
F = {"opt": "optimistic", "bau": "business as usual", "pes": "pessimistic"}


def main():
    if OUT.exists() and STAMP.exists() and not os.environ.get("AQUEDUCT_PROVINCES_REBUILD") and "--force" not in sys.argv:
        print("Aqueduct provinces: already built")
        return
    bt.tools(gdal=False)
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "openpyxl", "pyogrio", "shapely"], check=True)
    import openpyxl, pyogrio, shapely

    work = pathlib.Path(tempfile.mkdtemp())
    rk = zipfile.ZipFile(bt.download(RANKINGS, work / "rk.zip"))
    wb = openpyxl.load_workbook(io.BytesIO(rk.read(next(n for n in rk.namelist() if n.endswith(".xlsx")))), read_only=True)
    props = {}
    it = wb["province_baseline"].iter_rows(values_only=True)
    h = next(it)
    for r in it:
        d = dict(zip(h, r))
        p = props.setdefault(d["gid_1"], {"province": d["name_1"], "country": d["name_0"], "gid_1": d["gid_1"]})
        k = f"b_{d['indicator_name']}_{d['weight']}"
        p[k + "_l"], p[k + "_s"] = d["label"], d["score"]
        p[f"{LAB.get(d['indicator_name'], d['indicator_name'])}, {W.get(d['weight'], d['weight'])}"] = f"{d['label']} (score {d['score']})"
    it = wb["province_future"].iter_rows(values_only=True)
    h = next(it)
    for r in it:
        d = dict(zip(h, r))
        p = props.setdefault(d["gid_1"], {"province": d["name_1"], "country": d["name_0"], "gid_1": d["gid_1"]})
        k = f"f_{d['year']}_{d['scenario']}_{d['weight']}"
        p[k + "_l"], p[k + "_s"] = d["label"], round(d["score"], 3) if isinstance(d["score"], float) else d["score"]
        p[f"water stress {d['year']}, {F.get(d['scenario'], d['scenario'])}, {W.get(d['weight'], d['weight'])}"] = f"{d['label']} (score {p[k + '_s']})"

    zipfile.ZipFile(bt.download(RISK, work / "wr.zip")).extractall(work)
    gdb = next(work.rglob("*.gdb"))
    meta, _fids, wkb, fields = pyogrio.raw.read(str(gdb), layer="baseline_annual", columns=["gid_1"])
    geoms = shapely.from_wkb(wkb)
    groups = collections.defaultdict(list)
    for i, g in enumerate(fields[0]):
        groups[g].append(i)

    lines = work / "provinces.geojsonl"
    placed, t = 0, time.time()
    with open(lines, "w") as f:
        for gid, idx in groups.items():
            if gid not in props:
                continue
            u = shapely.union_all(shapely.make_valid(geoms[idx]), grid_size=1e-6)
            if u.is_empty:
                continue
            f.write(json.dumps({"type": "Feature", "properties": props[gid], "geometry": json.loads(shapely.to_geojson(u))}, ensure_ascii=False) + "\n")
            placed += 1
    print(f"Aqueduct provinces: {placed} outlines joined in {time.time() - t:.0f} s", flush=True)
    unplaced = sorted(f"{p['country']}: {p['province']} ({g})" for g, p in props.items() if g not in groups)
    z, size = bt.tile(lines, OUT, "provinces", maxzoom=10, min_maxzoom=6)
    STAMP.write_text(json.dumps({
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rankings": RANKINGS, "outlines": RISK,
        "provinces_ranked": len(props), "provinces_drawn": placed, "maxzoom": z, "bytes": size,
        "ranked_but_no_outline": unplaced,
    }, indent=1, ensure_ascii=False))
    print(f"Aqueduct provinces: {placed} of {len(props)} drawn; zoom {z}; {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
