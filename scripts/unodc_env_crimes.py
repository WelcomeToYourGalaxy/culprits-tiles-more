#!/usr/bin/env python3
"""Crimes that affect the environment, as each country's police record them
(UNODC Data Portal, "Crimes that affect the environment").

Asked 25 December: UNODC publishes wildlife seizures only by world region
(scripts/unodc_wildlife.py), so "is there any more local data to add?". This
table is by country: the offences police recorded each year from 2014, in
four kinds UNODC lists: trade or possession of protected or prohibited
species of fauna and flora; acts that result in the depletion or degradation
of natural resources; acts that cause environmental pollution or degradation;
and acts involving the movement or dumping of waste. These are offences
recorded, not seizures. Both of the portal's units are asked for (counts, and
the rate per 100,000 people); every figure that comes is kept.

Each of the map's four rows shades the newest year's count of one kind (or
the rate, where UNODC gives one); every year of all four is in the box.

Runs weekly. Writes nonhuman/unodc_env_crimes.json ({ISO3: {...}}) and
nonhuman/unodc_env_crimes_build.json.
"""
import csv, io, json, pathlib, subprocess, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

OUT = pathlib.Path("nonhuman")
STAMP = OUT / "unodc_env_crimes_build.json"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Culprits atlas build (welcometoyourgalaxy@gmail.com)"}
PAGE = "https://data.unodc.org/datareport/econ-environ"
UNITS = {"Counts": "count", "Rate per 100,000 population": "rate"}
EVERY_DAYS = 7
# UNODC's own wording of each offence (its misspellings included) -> the
# short key the map reads, and the words the box uses.
KINDS = {
    "Trade or possession of protected or prohibited species of faune and flora": ("wildlife", "trade or possession of protected or prohibited species"),
    "Acts that result in the depletion of degradation of natural resources": ("resources", "depletion or degradation of natural resources"),
    "Acts that cause environmental pollution or degradation": ("pollution", "environmental pollution or degradation"),
    "Acts involving the movement or dumping of waste": ("waste", "movement or dumping of waste"),
}
NAMES = {"Bolivia (Plurinational State of)": "BOL", "Iran (Islamic Republic of)": "IRN", "Kosovo under UNSCR 1244": "XKX",
         "Kosovo": "XKX", "Republic of Korea": "KOR", "Republic of Moldova": "MDA", "State of Palestine": "PSE",
         "Türkiye": "TUR", "United Kingdom (England and Wales)": "GB-EAW", "United Kingdom (Scotland)": "GB-SCT",
         "United Kingdom (Northern Ireland)": "GB-NIR", "Venezuela (Bolivarian Republic of)": "VEN",
         "China, Hong Kong Special Administrative Region": "HKG", "China, Macao Special Administrative Region": "MAC",
         "Iraq (Central Iraq)": "IRQ", "Iraq (Kurdistan Region)": "IRQ-KRG", "Netherlands (Kingdom of the)": "NLD",
         "United Republic of Tanzania": "TZA", "Democratic Republic of the Congo": "COD", "Syrian Arab Republic": "SYR",
         "Lao People's Democratic Republic": "LAO", "Micronesia (Federated States of)": "FSM", "Russian Federation": "RUS",
         "Viet Nam": "VNM", "Côte d'Ivoire": "CIV", "Côte d’Ivoire": "CIV", "Cabo Verde": "CPV", "Czechia": "CZE", "Eswatini": "SWZ",
         "North Macedonia": "MKD", "Brunei Darussalam": "BRN", "Saint Kitts and Nevis": "KNA", "Holy See": "VAT"}
# Parts of countries reported apart: their figures go in the whole country's
# box, and the whole country is shaded only from its own national figure.
FIELD = {"wildlife": "protected species", "resources": "natural resource", "pollution": "pollution", "waste": "waste"}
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
        print("UNODC environmental crimes: built recently, nothing to do.")
        return
    got = {u: fetch(u) for u in UNITS}
    if not any(got.values()):
        raise SystemExit("UNODC environmental crimes: neither download could be read")
    # The portal answers the same table whatever unit is asked for when it has
    # only one; each row says its own unit, and that is what is trusted.
    cells, names, unplaced, other_kinds, seen = {}, {}, set(), set(), set()
    for text in got.values():
        if not text:
            continue
        rows = list(csv.reader(io.StringIO(text)))
        head = rows[0]
        years = [(i, h.strip()) for i, h in enumerate(head) if h.strip().isdigit()]
        ui = next((i for i, h in enumerate(head) if h.strip().lower().startswith("unit")), 2)
        for r in rows[1:]:
            if len(r) < 4 or tuple(r) in seen:
                continue
            seen.add(tuple(r))
            country, offence, unit = r[0], r[1], UNITS.get(r[ui].strip(), r[ui].strip())
            code = iso3(country)
            if not code:
                unplaced.add(country)
                continue
            if offence not in KINDS:
                other_kinds.add(offence)
            key, _words = KINDS.get(offence, (offence, offence))
            names[code] = country
            for i, y in years:
                v = num(r[i]) if i < len(r) else None
                if v is not None:
                    cells.setdefault(code, {}).setdefault(key, {}).setdefault(unit, {})[int(y)] = v
    words = {k: w for k, w in KINDS.values()}
    out = {}
    for code, kinds in cells.items():
        home = PART_OF.get(code, code)
        rec = out.setdefault(home, {"name": {"GBR": "United Kingdom", "IRQ": "Iraq"}.get(home, names.get(home) or names[code]), "_lines": []})
        for key in sorted(kinds, key=lambda k: list(words).index(k) if k in words else 99):
            for unit, ys in sorted(kinds[key].items()):
                newest = max(ys)
                if code == home:
                    # Field names the box can show as they are.
                    f = f"{FIELD.get(key, key)} offences recorded" + ("" if unit == "count" else " per 100,000 people" if unit == "rate" else f" ({unit})")
                    rec[f], rec[f + ", year"] = ys[newest], newest
                tail = "" if unit == "count" else (" per 100,000 people" if unit == "rate" else f" ({unit})")
                rec["_lines"].append(("" if code == home else f"{names[code]}, ") + f"{words.get(key, key)}{tail}: " +
                                     ", ".join(f"{y} {ys[y]:,}" for y in sorted(ys, reverse=True)))
    for rec in out.values():
        rec["every_year"] = " | ".join(rec.pop("_lines"))
    OUT.mkdir(exist_ok=True)
    (OUT / "unodc_env_crimes.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    STAMP.write_text(json.dumps({
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "built_unix": int(time.time()),
        "source": PAGE, "countries": len(out),
        "countries_with": {FIELD[k]: sum(1 for v in out.values() if f"{FIELD[k]} offences recorded" in v) for k, _w in KINDS.values()},
        "rates_given": any("per 100,000" in f for v in out.values() for f in v),
        "offences_not_expected": sorted(other_kinds), "names_not_placed": sorted(unplaced),
    }, indent=1, ensure_ascii=False))
    print(f"UNODC environmental crimes: {len(out)} countries; " +
          ", ".join(f"{FIELD[k]} {sum(1 for v in out.values() if FIELD[k] + ' offences recorded' in v)}" for k, _w in KINDS.values()) + ".")


if __name__ == "__main__":
    main()
