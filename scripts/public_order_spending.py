#!/usr/bin/env python3
"""Government spending on public order and safety, and on police, country by
country (IMF Government Finance Statistics, expenditure by function, COFOG
division 03; read through DBnomics' copy, db.nomics.world/IMF/GFSCOFOG).

Asked 23 December ("police personnel + public order spending"); the IMF table
found 24 December. COFOG 03 is public order and safety, split into police
services (03.1), fire protection (03.2), law courts (03.3), prisons (03.4),
research (03.5) and the rest (03.6).

Every country, year, level of government and part is kept. The IMF reports
some countries for all levels of government together ("general government")
and others only for the central government, so a country's shading uses the
widest level it reports for its newest year, and its box names which level
that is and lists every other level and year too. Two measures are kept: share
of the country's economy (GDP) and share of all government spending.

Runs weekly. Writes police/public_order_spending.json ({ISO3: {...}}) and
police/public_order_build.json.
"""
import json, pathlib, subprocess, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

OUT = pathlib.Path("police")
STAMP = OUT / "public_order_build.json"
UA = {"User-Agent": "Mozilla/5.0 (Culprits atlas build; welcometoyourgalaxy@gmail.com)"}
API = "https://api.db.nomics.world/v22/series/IMF/GFSCOFOG/"
EVERY_DAYS = 7

PARTS = {"GF03": "all public order and safety", "GF0301": "police", "GF0302": "fire protection",
         "GF0303": "law courts", "GF0304": "prisons", "GF0305": "research on public order and safety",
         "GF0306": "other public order and safety"}
KEY = {"GF03": "all", "GF0301": "police", "GF0302": "fire", "GF0303": "courts", "GF0304": "prisons",
       "GF0305": "research", "GF0306": "other"}
# Widest first: the shading uses the first of these a country reports.
SECTORS = {"S13": "all levels of government (general government)",
           "S1321": "central government, with social security funds",
           "S1311": "central government, without social security funds",
           "S1311B": "central government budget only",
           "S1312": "state or provincial governments", "S1313": "local governments"}
UNITS = {"XDC_R_B1GQ": "gdp", "XDC_R_OTE": "spending"}


def due():
    if "--force" in sys.argv or not STAMP.exists():
        return True
    try:
        return time.time() - json.loads(STAMP.read_text())["built_unix"] > EVERY_DAYS * 86400
    except Exception:
        return True


def get_json(url):
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
                return json.load(r)
        except Exception as e:
            if attempt == 4:
                raise
            time.sleep(10 * (attempt + 1))


def iso3_of(a2, names):
    try:
        import pycountry
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pycountry"], check=True)
        import pycountry
    special = {"XK": "XKX", "KV": "XKX"}
    if a2 in special:
        return special[a2]
    c = pycountry.countries.get(alpha_2=a2)
    return c.alpha_3 if c else None


def main():
    if not due():
        print("Public order spending: built recently, nothing to do.")
        return
    mask = "A.." + "+".join(SECTORS) + "." + "+".join(UNITS) + "." + "+".join(PARTS)
    docs, offset = [], 0
    while True:
        d = get_json(API + urllib.parse.quote(mask, safe=".+") + f"?observations=1&limit=1000&offset={offset}&format=json")
        s = d["series"]
        docs += s["docs"]
        offset += len(s["docs"])
        if not s["docs"] or offset >= s["num_found"]:
            break
    labels = d.get("dataset", {}).get("dimensions_values_labels", {}).get("REF_AREA", {})

    data, skipped = {}, set()
    for x in docs:
        dim = x["dimensions"]
        a2 = dim["REF_AREA"]
        iso = iso3_of(a2, labels) if len(a2) == 2 else None
        if not iso:
            skipped.add(a2)
            continue
        rec = data.setdefault(iso, {"name": labels.get(a2, a2) if isinstance(labels, dict) else a2, "_s": {}})
        cell = rec["_s"].setdefault(dim["REF_SECTOR"], {})
        for p, v in zip(x.get("period") or [], x.get("value") or []):
            if v in (None, "NA"):
                continue
            cell.setdefault(p, {})[UNITS[dim["UNIT_MEASURE"]] + "_" + KEY[dim["COFOG_FUNCTION"]]] = round(float(v), 3)

    out = {}
    for iso, rec in data.items():
        newest = max((y for s in rec["_s"].values() for y, v in s.items() if "gdp_all" in v or "gdp_police" in v), default=None)
        if newest is None:
            newest = max((y for s in rec["_s"].values() for y in s), default=None)
        if newest is None:
            continue
        main_sector = next((s for s in SECTORS if newest in rec["_s"].get(s, {})), None)
        r = {"name": rec["name"], "year": int(newest), "level": SECTORS[main_sector]}
        r.update(rec["_s"][main_sector][newest])
        lines = []
        for s in SECTORS:
            for y in sorted(rec["_s"].get(s, {}), reverse=True):
                v = rec["_s"][s][y]
                bits = []
                for k, lab in KEY.items():
                    g, t = v.get("gdp_" + lab), v.get("spending_" + lab)
                    if g is not None or t is not None:
                        bits.append(f"{PARTS[k]} " + ", ".join(
                            ([f"{g}% of GDP"] if g is not None else []) + ([f"{t}% of government spending"] if t is not None else [])))
                if bits:
                    lines.append(f"{y}, {SECTORS[s]}: " + "; ".join(bits))
        # The police line on its own: the newest year any level reports it,
        # widest level first, which can be older than the total above.
        py = max((y for s in rec["_s"].values() for y, v in s.items() if "gdp_police" in v), default=None)
        if py:
            ps = next(s for s in SECTORS if "gdp_police" in rec["_s"].get(s, {}).get(py, {}))
            r["police_year"], r["police_level"] = int(py), SECTORS[ps]
            r["police_gdp"] = rec["_s"][ps][py]["gdp_police"]
            if "spending_police" in rec["_s"][ps][py]:
                r["police_spending"] = rec["_s"][ps][py]["spending_police"]
        r["every_year"] = " | ".join(lines)
        out[iso] = r

    OUT.mkdir(exist_ok=True)
    (OUT / "public_order_spending.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    STAMP.write_text(json.dumps({
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "built_unix": int(time.time()),
        "source": "IMF Government Finance Statistics, expenditure by function of government (COFOG), via DBnomics",
        "series": len(docs), "countries": len(out),
        "with_police_line": sum(1 for v in out.values() if "police_gdp" in v),
        "areas_not_countries": sorted(skipped),
        "dbnomics_indexed": d.get("dataset", {}).get("indexed_at"),
    }, indent=1))
    print(f"Public order spending: {len(out)} countries from {len(docs)} series.")


if __name__ == "__main__":
    main()
