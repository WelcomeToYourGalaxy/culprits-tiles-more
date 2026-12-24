#!/usr/bin/env python3
"""Plastic on farmland in Germany, 2020: mulch film on the soil and covers
over crops, hexagon by hexagon (Fabrizi, Fiener, Jagdhuber, Van Oost and
Wilken 2024, Zenodo 10.5281/zenodo.14055244, CC BY 4.0).

Asked 23 December (plastic used in agriculture; no worldwide map of plastic
mulch exists, the regional ones were accepted 24 December). The authors
detected plastic on Germany's farmland from Sentinel-1 and Sentinel-2 images
at 10 m and summed it over a grid of 3,359 hexagons of about 11,600 ha:
plastic-free farmland, plastic-mulched farmland and plastic covers above
vegetation, in hectares. They publish the grid twice: after masking out the
places they found to be false detections (their result) and before. Both are
kept here, side by side in each hexagon. The share of each hexagon's farmland
under plastic is worked out from their own hectares ((mulch + covers) /
farmland) and labelled as such.

A fixed release, built once; set PLASTIC_DE_REBUILD=1 to build it again.
Writes shapes/plastic_farmland_germany.geojson and its .build.json.
"""
import io, json, os, pathlib, subprocess, sys, tempfile, urllib.request, zipfile
from datetime import datetime, timezone

OUT = pathlib.Path("shapes/plastic_farmland_germany.geojson")
STAMP = OUT.with_suffix(".build.json")
RECORD = "https://zenodo.org/api/records/14055244"
UA = {"User-Agent": "Mozilla/5.0 (Culprits atlas build; welcometoyourgalaxy@gmail.com)"}
PARTS = {"ESR02_13.zip": "", "ESR02_14.zip": " (before false detections were masked out)"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r:
        return r.read()


def main():
    if OUT.exists() and STAMP.exists() and not os.environ.get("PLASTIC_DE_REBUILD") and "--force" not in sys.argv:
        print("plastic farmland Germany: already built (set PLASTIC_DE_REBUILD=1 to build again)")
        return
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyshp", "pyproj"], check=True)
    import shapefile
    from pyproj import CRS, Transformer
    rec = json.loads(get(RECORD))
    files = {f["key"]: f["links"]["self"] for f in rec["files"]}
    hexes, crs_seen = {}, None
    for key, tail in PARTS.items():
        work = pathlib.Path(tempfile.mkdtemp())
        zipfile.ZipFile(io.BytesIO(get(files[key]))).extractall(work)
        shp = next(work.rglob("*.shp"))
        prj = shp.with_suffix(".prj").read_text()
        crs_seen = prj
        tr = Transformer.from_crs(CRS.from_wkt(prj), "EPSG:4326", always_xy=True)
        r = shapefile.Reader(str(shp))
        for sr in r.iterShapeRecords():
            a = sr.record.as_dict()
            oid = a["OBJECTID"]
            h = hexes.setdefault(oid, {"geometry": None, "properties": {"hexagon": oid}})
            if h["geometry"] is None:
                ring = [[round(x, 6), round(y, 6)] for x, y in (tr.transform(px, py) for px, py in sr.shape.points)]
                if ring[0] != ring[-1]:
                    ring.append(ring[0])
                h["geometry"] = {"type": "Polygon", "coordinates": [ring]}
            p = h["properties"]
            mulch, cover, free, farm = (float(a.get(k) or 0) for k in ("pmf", "pcv", "pff", "agri_land"))
            p[f"plastic-mulched farmland, ha{tail}"] = round(mulch, 2)
            p[f"plastic covers above crops, ha{tail}"] = round(cover, 2)
            p[f"plastic-free farmland, ha{tail}"] = round(free, 2)
            p[f"farmland classified, ha{tail}"] = round(farm, 2)
            if farm > 0:
                p[f"share of farmland under plastic, %{tail} (worked out here)"] = round(100 * (mulch + cover) / farm, 3)
    feats = [{"type": "Feature", **h} for _, h in sorted(hexes.items())]
    menu = [
        {"label": "plastic-mulched farmland (hectares)", "field": "plastic-mulched farmland, ha", "scale": "log"},
        {"label": "plastic covers above crops (hectares)", "field": "plastic covers above crops, ha", "scale": "log"},
        {"label": "share of the farmland under plastic, mulch and covers together", "field": "share of farmland under plastic, % (worked out here)", "scale": "linear"},
        {"label": "share under plastic, before false detections were masked out", "field": "share of farmland under plastic, % (before false detections were masked out) (worked out here)", "scale": "linear"},
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"type": "FeatureCollection", "menu": menu, "features": feats}, ensure_ascii=False, separators=(",", ":")))
    tot = lambda k: round(sum(f["properties"].get(k, 0) for f in feats))
    STAMP.write_text(json.dumps({
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "record": RECORD,
        "doi": rec.get("doi"), "licence": (rec.get("metadata", {}).get("license") or {}).get("id"),
        "hexagons": len(feats), "source_projection": crs_seen[:80],
        "plastic_mulched_ha": tot("plastic-mulched farmland, ha"), "plastic_covers_ha": tot("plastic covers above crops, ha"),
        "farmland_ha": tot("farmland classified, ha"),
    }, indent=1))
    print(f"plastic farmland Germany: {len(feats)} hexagons; {tot('plastic-mulched farmland, ha'):,} ha mulched, {tot('plastic covers above crops, ha'):,} ha under covers.")


if __name__ == "__main__":
    main()
