#!/usr/bin/env python3
"""Mines, smelters and refineries with what they produce and who owns them
(Jasansky, Lieber, Giljum and Maus 2023, "An open database on global coal and
metal mine production", Scientific Data 10: 52; Zenodo 7369478, CC BY 4.0).

Asked 23 December (mining impact; SNL Metals & Mining is paid); suggested 24
December as the open stand-in for what SNL holds on single mines: 2,413
facilities with production of 80 materials, 2000 to 2021, gathered by hand
from over 1,900 company reports, each figure linked to its report.

Every facility with coordinates is a point; every table of the database is
read into its box, year by year: ore and coal mined and processed, metal and
other commodities produced (with grades and recovery), owners and operators,
reserves, mining waste, capacity, processing at smelters and refineries,
transport and exports, and the source reports. Material codes are written out
with the database's own material list. Facilities the database places only by
province or district (no coordinates) are kept whole in
mining/production_unplaced.json, not guessed onto the map.

A fixed release (version 1.0.3), so it is built once; set MINEPROD_REBUILD=1
to build it again. Writes mining/production_points.geojson,
mining/production_unplaced.json and mining/production_build.json.
"""
import csv, io, json, os, pathlib, sqlite3, struct, sys, tempfile, urllib.request, zipfile
from collections import defaultdict
from datetime import datetime, timezone

OUT = pathlib.Path("mining")
STAMP = OUT / "production_build.json"
RECORD = "https://zenodo.org/api/records/7369478"
UA = {"User-Agent": "Mozilla/5.0 (Culprits atlas build; welcometoyourgalaxy@gmail.com)"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r:
        return r.read()


def gpkg_points(blob):
    """The point(s) in a GeoPackage geometry: its 8-byte header, an optional
    envelope, then plain WKB (Point or MultiPoint). Empty gives []."""
    if not blob or blob[:2] != b"GP":
        return []
    flags = blob[3]
    env = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}.get((flags >> 1) & 7, 0)
    if flags & 0x10:          # the empty-geometry flag
        return []
    w = blob[8 + env:]

    def one(buf, at):
        bo = "<" if buf[at] == 1 else ">"
        t = struct.unpack(bo + "I", buf[at + 1:at + 5])[0] % 1000
        if t == 1:
            x, y = struct.unpack(bo + "dd", buf[at + 5:at + 21])
            return [(x, y)] if x == x and y == y else [], at + 21
        if t == 4:
            n = struct.unpack(bo + "I", buf[at + 5:at + 9])[0]
            pts, p = [], at + 9
            for _ in range(n):
                got, p = one(buf, p)
                pts += got
            return pts, p
        return [], len(buf)
    return one(w, 0)[0]


def nice(v):
    if v is None:
        return None
    v = str(v).strip()
    if v in ("", "NA", "nan"):
        return None
    try:
        f = float(v)
        if f != f or f in (float("inf"), float("-inf")):
            return v
        if f == int(f) and abs(f) < 1e15:
            return f"{int(f):,}"
        return f"{f:,.4g}" if abs(f) < 1 else f"{f:,.2f}".rstrip("0").rstrip(".")
    except ValueError:
        return v


def main():
    if STAMP.exists() and not os.environ.get("MINEPROD_REBUILD") and "--force" not in sys.argv:
        print("mine production: already built (set MINEPROD_REBUILD=1 to build again)")
        return
    rec = json.loads(get(RECORD))
    f = next(x for x in rec["files"] if x["key"].endswith(".zip"))
    z = zipfile.ZipFile(io.BytesIO(get(f["links"]["self"])))
    name = lambda tail: next(n for n in z.namelist() if n.endswith(tail))
    table = lambda t: list(csv.DictReader(io.TextIOWrapper(z.open(name(f"data/{t}.csv")), encoding="utf-8-sig")))

    mat = {r["material_id"]: r["material_name"] for r in table("material_ids")}
    m = lambda c: "; ".join(mat.get(x.strip(), x.strip()) for x in str(c).split(";")) if c else None
    sources = {r["source_id"]: (r["sources"], r["source_urls"]) for r in table("source_ids")}

    lines = defaultdict(lambda: defaultdict(list))   # facility -> section -> lines
    used_sources = defaultdict(set)

    def add(fid, section, year, text, src):
        if text:
            lines[fid][section].append((str(year or ""), text))
        for s in str(src or "").split(";"):
            if s.strip():
                used_sources[fid].add(s.strip())

    for r in table("commodities"):
        bits = [f"{m(r['commodity'])}: {nice(r['value_tonnes'])} t" + (f" from {m(r['material'])}" if r.get("material") else "")]
        for k, lab in (("grade_ppm", "grade (ppm)"), ("recovery_rate", "recovery"), ("amount_sold_tonnes", "sold (t)"), ("metal_payable_tonnes", "payable metal (t)")):
            if nice(r.get(k)):
                bits.append(f"{lab} {nice(r[k])}")
        add(r["facility_id"], "Metals and other commodities produced", r["year"], ", ".join(bits) + (f" [{r['comment']}]" if r.get("comment") else ""), r["source_id"])
    for r in table("coal"):
        add(r["facility_id"], "Coal", r["year"], f"{r['type']} ({m(r['material'])}): {nice(r['value_tonnes'])} t" +
            (f", sold {nice(r['amount_sold_tonnes'])} t" if nice(r.get("amount_sold_tonnes")) else ""), r["source_id"])
    for r in table("minerals"):
        add(r["facility_id"], "Ore mined and processed", r["year"], f"{r['type']} ({m(r['material'])}): {nice(r['value_tonnes'])} t" +
            (f", grade {nice(r['overall_grade_ppm'])} ppm" if nice(r.get("overall_grade_ppm")) else ""), r["source_id"])
    for r in table("ownership"):
        add(r["facility_id"], "Owners and operators", r["year"], "; ".join(x for x in [
            f"owners: {r['owners']}" if r.get("owners") else "", f"operators: {r['operators']}" if r.get("operators") else ""] if x), r["source_id"])
    for r in table("reserves"):
        add(r["facility_id"], "Reserves", r["year"], f"{m(r['commodity']) or m(r['material'])}: " + ", ".join(x for x in [
            f"{nice(r['mineral_value_tonnes'])} t of ore" if nice(r.get("mineral_value_tonnes")) else "",
            f"{nice(r['commodity_value_tonnes'])} t contained" if nice(r.get("commodity_value_tonnes")) else "",
            f"grade {nice(r['grade_ppm'])} ppm" if nice(r.get("grade_ppm")) else ""] if x), r["source_id"])
    for r in table("waste"):
        add(r["facility_id"], "Mining waste", r["year"], f"{r.get('waste_type') or 'waste'} ({r.get('type_mining') or ''}): {nice(r['value_tonnes'])} t" +
            (f" of {nice(r['total_material_tonnes'])} t moved" if nice(r.get("total_material_tonnes")) else "") +
            (f", stripping ratio {nice(r['stripping_ratio'])}" if nice(r.get("stripping_ratio")) else ""), r["source_id"])
    for r in table("capacity"):
        add(r["facility_id"], "Capacity", r["year"], f"{m(r['commodity']) or m(r['material'])}: {nice(r['value_tpa'])} t a year", r["source_id"])
    for r in table("processing"):
        add(r["facility_id"], "Processing", r["year"], f"{r.get('facility_type') or ''}: {r.get('input') or ''}" +
            (f" {nice(r['input_value_tonnes'])} t" if nice(r.get("input_value_tonnes")) else "") + f" into {r.get('output') or ''}" +
            (f" {nice(r['output_value_tonnes'])} t" if nice(r.get("output_value_tonnes")) else ""), r["source_id"])
    for r in table("transport"):
        add(r["facility_id"], "Transport and exports", r["year"], ", ".join(x for x in [
            m(r.get("product")) or "", f"{nice(r['value_tonnes'])} t" if nice(r.get("value_tonnes")) else "",
            f"to {r['transport_to']}" if r.get("transport_to") else "", f"by {r['transport_by']}" if r.get("transport_by") else "",
            f"exported to {r['export_to']}" if r.get("export_to") else ("exported" if r.get("export") == "Yes" else "")] if x), r["source_id"])

    tmp = pathlib.Path(tempfile.mkdtemp()) / "facilities.gpkg"
    tmp.write_bytes(z.read(name("data/facilities.gpkg")))
    con = sqlite3.connect(str(tmp))
    con.row_factory = sqlite3.Row
    feats, unplaced = [], []
    for row in con.execute("SELECT * FROM facilities"):
        r = dict(row)
        pts = gpkg_points(r.pop("geom"))
        r.pop("fid", None)
        fid = r["facility_id"]
        p = {"name": r.get("facility_name") or fid}
        for k, lab in (("facility_type", "kind"), ("primary_commodity", "main commodity"), ("commodities_products", "commodities and products"),
                       ("facility_equipment", "how it is worked"), ("activity_status", "status"), ("activity_status_year", "status as of"),
                       ("production_start", "producing since"), ("production_end", "stopped producing"),
                       ("surface_area_sq_km", "surface area (km\u00b2)"), ("concession_area_sq_km", "concession area (km\u00b2)"),
                       ("facility_other_names", "other names"), ("sub_site_name", "part of site"), ("sub_site_other_names", "part of site, other names"),
                       ("country", "country"), ("comment", "note")):
            v = nice(r.get(k)) if k not in ("production_start", "production_end", "activity_status_year") else (str(int(r[k])) if r.get(k) else None)
            if v:
                p[lab] = v
        used_sources[fid].update(s.strip() for s in str(r.get("source_id") or "").split(";") if s.strip())
        for section, items in lines.get(fid, {}).items():
            items = sorted(items, key=lambda t: t[0], reverse=True)
            p[section] = " | ".join(f"{y}: {t}" if y else t for y, t in items)
        newest_owner = (p.get("Owners and operators") or "").split(" | ")[0] or None
        if newest_owner:
            p["owners, newest year"] = newest_owner
        p["reports it rests on"] = " | ".join(f"{sources[s][0]} {sources[s][1]}".strip() if s in sources else s for s in sorted(used_sources[fid]))
        p["database id"] = fid
        if not pts:
            r["_reason"] = "no coordinates in the database; placed only by administrative area (GADM codes kept)"
            unplaced.append({**r, **p})
            continue
        x, y = pts[0]
        if len(pts) > 1:
            p["other locations given"] = "; ".join(f"{b:.5f}, {a:.5f}" for a, b in pts[1:])
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(x, 6), round(y, 6)]}, "properties": p})
    OUT.mkdir(exist_ok=True)
    (OUT / "production_points.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False, separators=(",", ":")))
    (OUT / "production_unplaced.json").write_text(json.dumps(unplaced, ensure_ascii=False, indent=0, default=str))
    with_prod = sum(1 for f in feats if any(k in f["properties"] for k in ("Metals and other commodities produced", "Coal", "Ore mined and processed")))
    STAMP.write_text(json.dumps({
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "record": RECORD, "version": rec.get("metadata", {}).get("version"), "licence": (rec.get("metadata", {}).get("license") or {}).get("id"),
        "facilities": len(feats) + len(unplaced), "placed": len(feats), "without_coordinates": len(unplaced),
        "placed_with_production": with_prod,
        "placed_with_owners": sum(1 for f in feats if "Owners and operators" in f["properties"]),
    }, indent=1))
    print(f"mine production: {len(feats)} facilities placed ({with_prod} with production), {len(unplaced)} without coordinates kept apart.")


if __name__ == "__main__":
    main()
