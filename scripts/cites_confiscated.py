#!/usr/bin/env python3
"""Confiscated or seized specimens in the CITES Trade Database (source code
"I"), country by country, 1975 on.

Asked 25 December ("all additional sources" of seizure data below the world
regions UNODC publishes). The CITES Trade Database is the record of the
permits countries report for trade in listed species; UNEP-WCMC publishes
all of it, shipment by shipment, as one download each year. 232,208 of its
29.2 million records (version 2026.1) carry the source code "I":
"confiscated or seized specimens".

What these are, and are not. They are not a count of seizures: countries
report those apart, to the CITES Illegal Trade Database, which is open to
governments only. CITES' own trade viewer says source "I" "primarily
represents trade in previously seized or confiscated" shipments now moved
legally (returned to the country they came from, sent for forensic tests,
placed with a zoo), with some seizures that countries chose to put in their
annual reports. The rows say so.

Every source-"I" record is counted, three ways: by the country importing,
by the country exporting, and by the country of origin where one is given.
A shipment can be reported by both ends; the database keeps both reports
and so does this count (each record says which end reported it).

Checked monthly; rebuilt when the download's version changes (--force, or
--file <zip> to read a copy already downloaded). Writes
nonhuman/cites_confiscated.json ({ISO3: {...}}),
nonhuman/cites_confiscated_unplaced.json and
nonhuman/cites_confiscated_build.json.
"""
import csv, io, json, pathlib, re, subprocess, sys, time, urllib.request, zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone

OUT = pathlib.Path("nonhuman")
STAMP = OUT / "cites_confiscated_build.json"
URL = "https://trade.cites.org/en/cites_trade/download_db"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Culprits atlas build (welcometoyourgalaxy@gmail.com)"}
EVERY_DAYS = 30
# CITES' own two-letter codes that are not a country's ISO code.
SPECIAL = {"XX": "unknown", "XV": "various", "HS": "high seas", "ZZ": "introduction from the sea", "XK": "Kosovo", "YD": "Democratic Yemen (former)",
           "AN": "Netherlands Antilles (former)", "CS": "Serbia and Montenegro (former)", "YU": "Yugoslavia (former)",
           "SU": "USSR (former)", "DD": "German Democratic Republic (former)", "ZC": "Czechoslovakia (former)",
           "XA": "French Antilles", "XC": "Caribbean", "XE": "Europe", "XF": "Africa", "XM": "South America", "XS": "Asia",
           "PC": "Pacific Islands (Trust Territory, former)", "ZR": "Zaire (former)", "BU": "Burma (former)", "TP": "East Timor (former)"}
ISO_FOR = {"XK": "XKX"}
WAYS = (("Importer", "importer"), ("Exporter", "exporter"), ("Origin", "origin"))


def version():
    try:
        r = urllib.request.urlopen(urllib.request.Request(URL, headers=UA, method="HEAD"), timeout=120)
        m = re.search(r'filename="?([^";]+)', r.headers.get("content-disposition") or "")
        return m.group(1) if m else None
    except Exception as e:
        print(f"CITES: the download's name could not be read ({e})", flush=True)
        return None


def top(counter, n=15):
    return "; ".join(f"{k or 'not given'} {v:,}" for k, v in counter.most_common(n)) + (f"; and {len(counter) - n:,} more" if len(counter) > n else "")


def main():
    try:
        old = json.loads(STAMP.read_text())
    except Exception:
        old = {}
    force = "--force" in sys.argv or "--file" in sys.argv
    if not force and old and time.time() - old.get("checked_unix", 0) < EVERY_DAYS * 86400:
        print("CITES confiscated: checked recently, nothing to do.")
        return
    ver = version()
    if not force and old and ver and ver == old.get("file"):
        old["checked_unix"] = int(time.time())
        STAMP.write_text(json.dumps(old, indent=1, ensure_ascii=False))
        print(f"CITES confiscated: still {ver}, nothing to do.")
        return
    if "--file" in sys.argv:
        src = pathlib.Path(sys.argv[sys.argv.index("--file") + 1]).expanduser()
    else:
        src = pathlib.Path("/tmp/cites_trade.zip")
        subprocess.run(["curl", "-sS", "-L", "--fail", "--retry", "5", "-A", UA["User-Agent"], "-o", str(src), URL], check=True)
    try:
        import pycountry
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pycountry"], check=True)
        import pycountry
    C = defaultdict(lambda: {w: 0 for _c, w in WAYS} | {"year": {w: Counter() for _c, w in WAYS}, "taxa": Counter(), "term": Counter(),
                                                        "partner": Counter(), "purpose": Counter()})
    total = kept = 0
    years, reporter = Counter(), Counter()
    z = zipfile.ZipFile(src)
    for n in sorted(x for x in z.namelist() if x.lower().endswith(".csv")):
        with z.open(n) as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8", errors="replace")):
                total += 1
                if r["Source"] != "I":
                    continue
                kept += 1
                years[r["Year"]] += 1
                reporter[r["Reporter.type"]] += 1
                for col, w in WAYS:
                    code = r[col].strip()
                    if not code:
                        continue
                    c = C[code]
                    c[w] += 1
                    c["year"][w][r["Year"]] += 1
                    if w == "importer":
                        c["taxa"][r["Taxon"]] += 1
                        c["term"][r["Term"]] += 1
                        c["partner"][r["Exporter"].strip()] += 1
                        c["purpose"][r["Purpose"].strip()] += 1
    print(f"CITES: {total:,} records read, {kept:,} with source I", flush=True)
    purposes = {"B": "breeding in captivity", "E": "educational", "G": "botanical garden", "H": "hunting trophy", "L": "law enforcement, judicial or forensic",
                "M": "medical", "N": "reintroduction to the wild", "P": "personal", "Q": "circus or travelling exhibition", "S": "scientific",
                "T": "commercial", "Z": "zoo", "": "not given"}

    def name_of(code):
        if code in SPECIAL:
            return SPECIAL[code]
        c = pycountry.countries.get(alpha_2=code)
        return c.name if c else code

    out, unplaced = {}, []
    for code, c in sorted(C.items()):
        pc = pycountry.countries.get(alpha_2=code)
        iso = ISO_FOR.get(code) or (pc.alpha_3 if pc and code not in SPECIAL else None)
        ys = lambda w: ", ".join(f"{y} {c['year'][w][y]:,}" for y in sorted(c["year"][w], reverse=True))
        rec = {"name": name_of(code), "records as importer": c["importer"], "records as exporter": c["exporter"], "records as country of origin": c["origin"],
               "every_year": " | ".join(x for x in (
                   f"records with this country importing: {ys('importer')}" if c["importer"] else "",
                   f"records with this country exporting: {ys('exporter')}" if c["exporter"] else "",
                   f"records with this country as the origin: {ys('origin')}" if c["origin"] else "",
                   f"imported here, by species: {top(c['taxa'], 20)}" if c["importer"] else "",
                   f"imported here, in what form: {top(c['term'], 15)}" if c["importer"] else "",
                   f"imported here, for what purpose: {top(Counter({purposes.get(k, k): v for k, v in c['purpose'].items()}), 12)}" if c["importer"] else "",
                   f"imported here, exported from: {top(Counter({name_of(k) if k else '': v for k, v in c['partner'].items()}), 15)}" if c["importer"] else "") if x)}
        if iso:
            out[iso] = rec
        else:
            rec["CITES code"] = code
            unplaced.append(rec)
    OUT.mkdir(exist_ok=True)
    (OUT / "cites_confiscated.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    (OUT / "cites_confiscated_unplaced.json").write_text(json.dumps(unplaced, ensure_ascii=False, indent=1))
    STAMP.write_text(json.dumps({
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "checked_unix": int(time.time()),
        "file": ver or src.name, "source": URL, "records": total, "source_I_records": kept,
        "reported_by": {{"I": "the importing country", "E": "the exporting country"}.get(k, k or "not given"): v for k, v in reporter.items()},
        "years": [min(years), max(years)] if years else None, "countries": len(out),
        "codes_not_placed": {u["CITES code"]: u["name"] for u in unplaced},
        "citation": "Full CITES Trade Database Download. Compiled by UNEP-WCMC, Cambridge, UK for the CITES Secretariat, Geneva, Switzerland. Available at: trade.cites.org.",
    }, indent=1, ensure_ascii=False))
    print(f"CITES confiscated: {len(out)} countries, {len(unplaced)} codes kept apart.")


if __name__ == "__main__":
    main()
