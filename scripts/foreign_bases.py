#!/usr/bin/env python3
"""
Foreign military bases worldwide, open and closed (asked 23 December: World
BEYOND War's "Military Empires" map, worldbeyondwar.org/military-empires).

Every base a country keeps on another's soil or in a territory it holds, as
World BEYOND War lists them: the files its own map reads. Its page does not
let another site's page read them, so they are copied here, every base and
every field as given, with the host country's own entry (personnel, land,
construction spending, protests) written into each base's record.

  military/foreign_bases_open.geojson
  military/foreign_bases_closed.geojson
  military/foreign_bases.build.json

World BEYOND War's page states no licence for the data; it is credited and
linked on the row, and permission is asked for (the owner's list).

Weekly; FOREIGN_BASES_REBUILD=1 or a run by hand builds at once.
"""
import json, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import nhcommon as nh  # noqa: E402

nh.OUT = pathlib.Path("military")
NAME = "foreign_bases"
BASE = "https://worldbeyondwar.org/js/wbw-bases-{k}-data.json"
PAGE = "https://worldbeyondwar.org/military-empires/"
UA = {"User-Agent": "Mozilla/5.0 (Culprits atlas build; welcometoyourgalaxy@gmail.com)"}
# Their column names, as plain words for the box.
WORDS = {"operatingCountry": "country running the base", "hostCountry": "where it is", "baseName": "name", "openingDate": "opened",
         "closedDate": "closed", "baseUsage": "who uses it", "component": "branch", "explanatoryNotes": "about it",
         "noteForConsideration": "World BEYOND War's note", "status": "status", "sources": "sources", "url": "source link",
         "city": "city", "buildings": "buildings", "totalAcres": "acres", "militaryConstructionFunding(M)": "construction funding, million US dollars",
         "totalLandEst": "land, estimate", "droneBase": "drone base", "nato": "NATO", "nuclearWeapon": "nuclear weapons",
         "unknownLocation": "exact place unknown", "protest": "protested", "reason": "why it closed", "image": "picture",
         "baseKey": "World BEYOND War's key", "version": "their version", "lastModifiedAt": "last changed", "lastCheckedAt": "last checked",
         "date": "date noted"}
HOST = {"governmentType": "host's government", "personnelEst": "foreign troops in the host, estimate", "landEst": "land held in the host, acres, estimate",
        "militaryConstruction": "construction spending in the host", "protests": "protests in the host", "sources": "host figures from"}


def clean(v):
    if isinstance(v, str):
        v = v.strip()
    return None if v in ("", None) else v


def main():
    if not nh.due(NAME, 7, "FOREIGN_BASES_REBUILD"):
        return
    report = {}
    try:
        hosts = {clean(c.get("countryName")): c for c in json.loads(nh.get(BASE.format(k="countries"), headers=UA))}
    except Exception as e:
        hosts, report["host countries"] = {}, f"not read: {e}"[:200]
    made = 0
    for kind, rel in (("active", "foreign_bases_open.geojson"), ("closed", "foreign_bases_closed.geojson")):
        try:
            feats = json.loads(nh.get(BASE.format(k=kind), headers=UA)).get("features", [])
        except Exception as e:
            report[kind] = f"not read: {e}"[:200]
            continue
        out, no_place = [], 0
        for f in feats:
            xy = (f.get("geometry") or {}).get("coordinates") or []
            p = f.get("properties") or {}
            try:
                lon, lat = float(xy[0]), float(xy[1])
                assert -180 <= lon <= 180 and -90 <= lat <= 90
            except Exception:
                no_place += 1
                continue
            props = {}
            for k, v in p.items():
                v = clean(v)
                if v is not None:
                    props[WORDS.get(k, k)] = v
            for k, words in HOST.items():
                v = clean((hosts.get(clean(p.get("hostCountry"))) or {}).get(k))
                if v is not None:
                    props[words] = v
            props["from"] = PAGE
            out.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]}, "properties": props})
        if out:
            nh.write_json(rel, {"type": "FeatureCollection", "features": out})
            made += 1
        by = {}
        for f in out:
            c = f["properties"].get("country running the base", "?")
            by[c] = by.get(c, 0) + 1
        report[kind] = {"bases": len(out), "given no place (left out of the map, none dropped otherwise)": no_place,
                        "by country running them": dict(sorted(by.items(), key=lambda kv: -kv[1]))}
    nh.write_stamp(NAME, dict(report, failed=made < 2))


if __name__ == "__main__":
    main()
