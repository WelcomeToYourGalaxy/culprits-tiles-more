#!/usr/bin/env python3
"""Greenhouses outlined by hand in five farming regions, the ground truth of a
2026 review of the worldwide greenhouse maps (Aguilar, Nemmaoui, Senel and
Aguilar, "Large-scale mapping of plastic-covered greenhouses by satellite
imagery: existing global maps", IEEE JSTARS 2026; dataset Zenodo
10.5281/zenodo.19487196, CC BY 4.0).

Asked 24 December ("what about Large-Scale Mapping of Plastic-Covered
Greenhouses ... Existing Global Maps"). The review checks Tong et al. 2024
and Global-PCG-10 (both on the map) against greenhouses its authors outlined
by hand in Agadir (Morocco), Almería (Spain), Antalya (Turkey), Nantong and
Weifang (China), for one or two dates each. Every outline of every date is
kept, with its class as the file gives it: GH greenhouse, NGH not
greenhouse (the rest of the study area), and CGH, a class the dataset does
not explain. The review's classification files and accuracy tables stay in
the record.

A fixed release, built once (GH_REFERENCE_REBUILD=1 to rebuild). Writes
shapes/greenhouses/reference.pmtiles (layer "outlines") and its build.json.
"""
import io, json, os, pathlib, re, subprocess, sys, tempfile, zipfile
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import buildtools as bt  # noqa: E402

OUT = pathlib.Path("shapes/greenhouses/reference.pmtiles")
STAMP = OUT.with_suffix(".build.json")
RECORD = "https://zenodo.org/api/records/19487196"
PLACES = {"Agadir": "Agadir, Morocco", "Almeria": "Almería, Spain", "Antalya": "Antalya, Turkey", "Nantong": "Nantong, China", "Weifang": "Weifang, China"}
CLASS = {"GH": "greenhouse", "NGH": "not greenhouse (the rest of the study area)", "CGH": "CGH (a class the dataset does not explain)"}
RANK = {"NGH": 0, "CGH": 1, "GH": 2}


def main():
    if OUT.exists() and STAMP.exists() and not os.environ.get("GH_REFERENCE_REBUILD") and "--force" not in sys.argv:
        print("greenhouse reference outlines: already built")
        return
    bt.tools(gdal=False)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyshp", "pyproj"], check=True)
    import shapefile
    from pyproj import CRS, Transformer
    import urllib.request
    rec = json.loads(urllib.request.urlopen(urllib.request.Request(RECORD, headers=bt.UA), timeout=120).read())
    f = rec["files"][0]
    work = pathlib.Path(tempfile.mkdtemp())
    z = zipfile.ZipFile(bt.download(f["links"]["self"], work / f["key"]))
    names = [n for n in z.namelist() if re.search(r"/SHP_GH_NGH_[^/]+/[^/]+\.(shp|shx|dbf|prj|cpg)$", n)]
    z.extractall(work, names)
    lines = work / "outlines.geojsonl"
    n, per = 0, {}
    with lines.open("w") as w:
        for shp in sorted(work.rglob("*.shp")):
            place = PLACES.get(shp.parts[-3], shp.parts[-3])
            m = re.search(r"(\d{2})(\d{2})(\d{4})$", shp.stem)
            date = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else "date not given in the file name"
            tr = Transformer.from_crs(CRS.from_wkt(shp.with_suffix(".prj").read_text()), "EPSG:4326", always_xy=True)
            r = shapefile.Reader(str(shp))
            for sr in r.iterShapeRecords():
                c = sr.record.as_dict().get("Class_GH")
                pts = sr.shape.points
                parts = list(sr.shape.parts) + [len(pts)]
                rings = [[[round(v, 7) for v in tr.transform(*pts[i])] for i in range(parts[k], parts[k + 1])] for k in range(len(parts) - 1)]
                p = {"place": place, "date": date, "class": CLASS.get(c, c), "class code": c, "class order": RANK.get(c, 1), "file": shp.name}
                w.write(json.dumps({"type": "Feature", "properties": p, "geometry": {"type": "Polygon", "coordinates": rings}}, ensure_ascii=False) + "\n")
                n += 1
                per[f"{place} {date} {c}"] = per.get(f"{place} {date} {c}", 0) + 1
    z_, size = bt.tile(lines, OUT, "outlines", maxzoom=16, min_maxzoom=12)
    STAMP.write_text(json.dumps({"built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "record": RECORD,
                                 "licence": (rec["metadata"].get("license") or {}).get("id"), "outlines": n, "by_place_date_class": per,
                                 "maxzoom": z_, "bytes": size}, indent=1, ensure_ascii=False))
    print(f"greenhouse reference outlines: {n}, zoom {z_}, {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
