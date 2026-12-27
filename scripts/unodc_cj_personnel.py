#!/usr/bin/env python3
"""Police officers, and the rest of the criminal justice system's staff,
country by country (UNODC Data Portal, Criminal Justice Personnel).

Asked 23 December ("global map of police personnel"); UNODC's portal moved
to data.unodc.org, found 24 December. The portal gives, for each country and
year from 2003, police personnel (and those of them in administration,
prevention and detention), prosecution personnel, professional judges and
magistrates, and prison staff (and those of them in surveillance, education
and health, and administration), each by sex, as counts and as a rate per
100,000 people. Both downloads are read whole and every figure is kept.

The map's row shades police personnel per 100,000 people, all sexes, in the
newest year a country reports; every other figure is in the country's box.

Runs weekly. Writes police/unodc_personnel.json ({ISO3: {...}}) and
police/unodc_personnel_build.json.
"""
import csv, io, json, pathlib, subprocess, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

OUT = pathlib.Path("police")
STAMP = OUT / "unodc_personnel_build.json"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Culprits atlas build (welcometoyourgalaxy@gmail.com)"}
PAGE = "https://data.unodc.org/datareport/cjs-personnel"
UNITS = {"Counts": "count", "Rate per 100,000 population": "rate"}
EVERY_DAYS = 7
# UNODC's own spelling ("personel") is kept in the data; the box reads well.
WORDS = {"Police personel": "police", "Police personel - responsible for administration": "police in administration",
         "Police personel - responsible for prevention": "police in prevention", "Police personel - responsible for detention": "police in detention",
         "Prosecution personnel": "prosecution staff", "Professional Judges or Magistrate": "judges and magistrates",
         "Prison Staff": "prison staff", "Prison Staff - responsible for surveillance": "prison staff in surveillance",
         "Prison Staff - responsible for education/training/health": "prison staff in education, training and health",
         "Prison Staff - responsible for administration/management/other": "prison staff in administration and other work",
         "Criminal Justice Personnel": "criminal justice personnel"}
NAMES = {"Bolivia (Plurinational State of)": "BOL", "Iran (Islamic Republic of)": "IRN", "Kosovo under UNSCR 1244": "XKX",
         "Kosovo": "XKX", "Republic of Korea": "KOR", "Republic of Moldova": "MDA", "State of Palestine": "PSE",
         "Türkiye": "TUR", "United Kingdom (England and Wales)": "GB-EAW", "United Kingdom (Scotland)": "GB-SCT",
         "United Kingdom (Northern Ireland)": "GB-NIR", "Venezuela (Bolivarian Republic of)": "VEN",
         "China, Hong Kong Special Administrative Region": "HKG", "China, Macao Special Administrative Region": "MAC",
         "Iraq (Central Iraq)": "IRQ", "Iraq (Kurdistan Region)": "IRQ-KRG", "Netherlands (Kingdom of the)": "NLD",
         "United Republic of Tanzania": "TZA", "Democratic Republic of the Congo": "COD", "Syrian Arab Republic": "SYR",
         "Lao People's Democratic Republic": "LAO", "Micronesia (Federated States of)": "FSM", "Russian Federation": "RUS",
         "Viet Nam": "VNM", "Côte d'Ivoire": "CIV", "Côte d’Ivoire": "CIV", "Cabo Verde": "CPV", "Czechia": "CZE", "Eswatini": "SWZ",
         "North Macedonia": "MKD", "Brunei Darussalam": "BRN", "Saint Kitts and Nevis": "KNA"}
# Parts of countries reported apart: their figures go in the whole country's
# box, and the whole country is shaded only from its own national figure.
PART_OF = {"GB-EAW": "GBR", "GB-SCT": "GBR", "GB-NIR": "GBR", "IRQ-KRG": "IRQ"}


def due():
    if "--force" in sys.argv or not STAMP.exists():
        return True
    try:
        return time.time() - json.loads(STAMP.read_text())["built_unix"] > EVERY_DAYS * 86400
    except Exception:
        return True


def fetch(unit):
    q = urllib.parse.urlencode({"submitted": 1, "unitofmeasurement": unit, "year_start": 2003, "year_end": datetime.now().year,
                                "download": "csv"})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{PAGE}?{q}", headers=UA), timeout=900) as r:
                t = r.read().decode("utf-8-sig")
            if t.lstrip().startswith("Country,"):
                return t
            print(f"UNODC {unit}: not a CSV ({t[:120]!r})", flush=True)
        except Exception as e:
            print(f"UNODC {unit}: {e}", flush=True)
        time.sleep(30 * (attempt + 1))
    return None


def iso3(name):
    if name in NAMES:
        return NAMES[name]
    try:
        import pycountry
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pycountry"], check=True)
        import pycountry
    try:
        return pycountry.countries.lookup(name).alpha_3
    except LookupError:
        try:
            return pycountry.countries.search_fuzzy(name)[0].alpha_3
        except Exception:
            return None


def num(v):
    v = (v or "").strip().replace(",", "")
    try:
        f = float(v)
        return int(f) if f == int(f) else round(f, 2)
    except ValueError:
        return None


def main():
    if not due():
        print("UNODC personnel: built recently, nothing to do.")
        return
    got = {u: fetch(u) for u in UNITS}
    if not any(got.values()):
        raise SystemExit("UNODC personnel: neither download could be read")
    data, unplaced = {}, set()
    for unit, text in got.items():
        if not text:
            continue
        rows = list(csv.reader(io.StringIO(text)))
        head = rows[0]
        years = [(i, h) for i, h in enumerate(head) if h.strip().isdigit()]
        for r in rows[1:]:
            if len(r) < 4:
                continue
            country, _ind, cat, sex = r[0], r[1], r[2], r[3]
            code = iso3(country)
            if not code:
                unplaced.add(country)
                continue
            home = PART_OF.get(code, code)
            rec = data.setdefault(home, {"name": country if home == code else None, "_v": {}})
            if home == code:
                rec["name"] = country
            for i, y in years:
                v = num(r[i]) if i < len(r) else None
                if v is None:
                    continue
                rec["_v"].setdefault((code, country), {}).setdefault(y, {})[(WORDS.get(cat, cat), sex.lower(), UNITS[unit])] = v
    out = {}
    for home, rec in data.items():
        lines, best = [], None
        for (code, country), years in sorted(rec["_v"].items(), key=lambda kv: (kv[0][0] != home, kv[0][1])):
            for y in sorted(years, reverse=True):
                cells = years[y]
                if code == home and ("police", "total", "rate") in cells and best is None:
                    best = (int(y), cells[("police", "total", "rate")], cells.get(("police", "total", "count")),
                            cells.get(("police", "female", "count")))
                parts = {}
                for (what, sex, kind), v in cells.items():
                    parts.setdefault((what, sex), {})[kind] = v
                bits = []
                for (what, sex), kv in sorted(parts.items()):
                    s = f"{what}" + ("" if sex == "total" else f" ({sex})") + ": " + ", ".join(
                        ([f"{kv['count']:,}"] if "count" in kv else []) + ([f"{kv['rate']} per 100,000 people"] if "rate" in kv else []))
                    bits.append(s)
                lines.append(f"{y}" + ("" if code == home else f", {country}") + ": " + "; ".join(bits))
        whole = {"GBR": "United Kingdom", "IRQ": "Iraq"}.get(home, home)
        r = {"name": rec["name"] or whole, "every_year": " | ".join(lines)}
        if best:
            r["year"], r["police_per_100k"] = best[0], best[1]
            if best[2] is not None:
                r["police"] = best[2]
            if best[3] is not None and best[2]:
                r["police_women"] = best[3]
        out[home] = r
    OUT.mkdir(exist_ok=True)
    (OUT / "unodc_personnel.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    STAMP.write_text(json.dumps({
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "built_unix": int(time.time()),
        "source": PAGE, "units_read": [u for u, t in got.items() if t], "countries": len(out),
        "with_police_rate": sum(1 for v in out.values() if "police_per_100k" in v),
        "names_not_placed": sorted(unplaced),
    }, indent=1, ensure_ascii=False))
    print(f"UNODC personnel: {len(out)} countries, {sum(1 for v in out.values() if 'police_per_100k' in v)} with a police rate.")


if __name__ == "__main__":
    main()
