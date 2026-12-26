#!/usr/bin/env python3
"""Wildlife shipments seized at United States ports, 2000 to 2014 (US Fish
and Wildlife Service, LEMIS, as cleaned and published by EcoHealth Alliance).

Asked 25 December ("is there any more local data to add?", after UNODC's
wildlife seizures turned out to be regional only). LEMIS is the Service's
record of every declared wildlife import: 5.5 million records in more than
2 million shipments. Each record says what the Service did with it; 53,030
records (36,799 shipments) were seized. Each carries the port of entry, the
country the wildlife came from, the country it was shipped from, what it was
and how much. Eskew et al. 2020, Scientific Data 7: 22; Zenodo 3565869,
CC BY 4.0.

Two things are made from it, every seized record counted:
  - a point for each port of entry (nonhuman/lemis_seized_ports.geojson),
    placed at the town LEMIS names (looked up once through OpenStreetMap,
    with the state taken from the Service's list of ports, 50 CFR 14.12 to
    14.19, where a name alone could be more than one town);
  - a figure for each country (nonhuman/lemis_seized_countries.json): the
    seized records whose wildlife originated there, and those shipped from
    there.
Records LEMIS files under one of the Service's seven regions, or under an
unknown port or country, are counted in nonhuman/lemis_seized_unplaced.json.

Not copied onto the map: the importer's and the foreign sender's names
(us_co, foreign_co). Many are private people; the names stay in the source.

A fixed release, built once (--force to rebuild; --file <csv> reads a copy
already downloaded).
"""
import csv, json, pathlib, subprocess, sys, time, urllib.parse, urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone

OUT = pathlib.Path("nonhuman")
STAMP = OUT / "lemis_seized_build.json"
REC = "https://zenodo.org/api/records/3565869"
UA = {"User-Agent": "Culprits atlas build (welcometoyourgalaxy@gmail.com)"}
DISP = {"S": "seized", "A": "abandoned", "R": "re-exported", "C": "cleared"}
# Port code -> what to look up. The state is the Service's own for its
# designated, border and special ports; for the rest it is the well-known
# town of that name on the border or coast the port sits on.
PORTS = {
    "AG": "Hagåtña, Guam", "AL": "Alcan Border, Alaska, USA", "AN": "Anchorage, Alaska, USA", "AT": "Atlanta, Georgia, USA",
    "BA": "Baltimore, Maryland, USA", "BL": "Blaine, Washington, USA", "BN": "Buffalo, New York, USA", "BO": "Boston, Massachusetts, USA",
    "BV": "Brownsville, Texas, USA", "CA": "Calais, Maine, USA", "CH": "Chicago, Illinois, USA", "CL": "Cleveland, Ohio, USA",
    "CP": "Champlain, New York, USA", "CX": "Calexico, California, USA", "DE": "Detroit, Michigan, USA",
    "DF": "Dallas/Fort Worth International Airport, Texas, USA", "DG": "Douglas, Arizona, USA", "DL": "Derby Line, Vermont, USA",
    "DN": "Denver, Colorado, USA", "DR": "Del Rio, Texas, USA", "DS": "Dunseith, North Dakota, USA",
    "DU": "Washington Dulles International Airport, Virginia, USA", "EA": "Eastport, Idaho, USA", "EL": "El Paso, Texas, USA",
    "FB": "Fairbanks, Alaska, USA", "GP": "Grand Portage, Minnesota, USA", "HA": "Honolulu, Hawaii, USA", "HN": "Houston, Texas, USA",
    "HO": "Houlton, Maine, USA", "HS": "Highgate Springs, Vermont, USA", "IF": "International Falls, Minnesota, USA",
    "JK": "Jackman, Maine, USA", "JU": "Juneau, Alaska, USA", "LA": "Los Angeles, California, USA", "LK": "Lukeville, Arizona, USA",
    "LO": "Louisville, Kentucky, USA", "LR": "Laredo, Texas, USA", "LV": "Las Vegas, Nevada, USA", "MC": "McAllen, Texas, USA",
    "ME": "Memphis, Tennessee, USA", "MI": "Miami, Florida, USA", "MP": "Minneapolis, Minnesota, USA", "NF": "Norfolk, Virginia, USA",
    "NG": "Nogales, Arizona, USA", "NO": "New Orleans, Louisiana, USA", "NW": "Newark, New Jersey, USA", "NY": "New York, New York, USA",
    "PA": "Philadelphia, Pennsylvania, USA", "PB": "Pembina, ND 58271, USA", "PH": "Port Huron, Michigan, USA",
    "PL": "Portal, North Dakota, USA", "PT": "Portland, Oregon, USA", "PX": "Phoenix, Arizona, USA", "RY": "Raymond, Montana, USA",
    "SE": "Seattle, Washington, USA", "SF": "San Francisco, California, USA", "SJ": "San Juan, Puerto Rico",
    "SL": "San Luis, Arizona, USA", "SP": "Saipan, Northern Mariana Islands", "SS": "Sault Ste. Marie, Michigan, USA",
    "SU": "Sumas, Washington, USA", "SW": "Sweetgrass, Toole County, Montana, USA", "SY": "San Ysidro, San Diego, California, USA",
    "TP": "Tampa, Florida, USA",
}
# LEMIS country codes that are not the ISO two-letter code of the same place.
CODES = {"XX": None, "UK": "GBR", "AN": "ANT", "ZR": "COD", "YU": "YUG", "CS": "SCG", "TP": "TLS", "XK": "XKX", "KV": "XKX"}


def get_json(url):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300).read())


def top(counter, n=15, names=None):
    names = names or {}
    return "; ".join(f"{names.get(k, k)} {v:,}" for k, v in counter.most_common(n)) + \
        (f"; and {len(counter) - n:,} more" if len(counter) > n else "")


def years(counter):
    return ", ".join(f"{y} {counter[y]:,}" for y in sorted(counter))


def main():
    if STAMP.exists() and "--force" not in sys.argv:
        print("LEMIS seizures: already built")
        return
    try:
        import pycountry
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pycountry"], check=True)
        import pycountry
    rec = get_json(REC)
    links = {f["key"]: f["links"]["self"] for f in rec["files"]}
    if "--file" in sys.argv:
        src = pathlib.Path(sys.argv[sys.argv.index("--file") + 1]).expanduser()
    else:
        src = pathlib.Path("/tmp/lemis.csv")
        subprocess.run(["curl", "-sS", "-L", "--fail", "--retry", "5", "-o", str(src), links["lemis_2000_2014_cleaned.csv"]], check=True)
    codes = list(csv.DictReader(urllib.request.urlopen(urllib.request.Request(links["lemis_codes.csv"], headers=UA), timeout=300).read().decode("utf-8").splitlines()))
    words = defaultdict(dict)
    for c in codes:
        words[c["field"]][c["code"]] = c["value"]

    def iso3(code):
        if code in CODES:
            return CODES[code]
        c = pycountry.countries.get(alpha_2=code)
        if c:
            return c.alpha_3
        try:
            return pycountry.countries.lookup(words["country"].get(code, "")).alpha_3
        except LookupError:
            return None

    P = defaultdict(lambda: {"disp": Counter(), "ships": set(), "year": Counter(), "taxa": Counter(), "what": Counter(),
                             "form": Counter(), "from": Counter(), "origin": Counter(), "refused": 0})
    C = defaultdict(lambda: {"origin": 0, "from": 0, "oy": Counter(), "fy": Counter(), "taxa": Counter(), "what": Counter(), "ports": Counter()})
    total = seized = 0
    ships = set()
    csv.field_size_limit(1 << 30)
    with open(src, encoding="utf-8", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            total += 1
            port = r["port"]
            p = P[port]
            p["disp"][r["disposition"]] += 1
            if r["disposition"] != "S":
                continue
            seized += 1
            ships.add(r["control_number"])
            p["ships"].add(r["control_number"])
            y = r["shipment_year"]
            what = (r["generic_name"] if r["generic_name"] not in ("NA", "") else r["genus"]).strip().lower() or "not named"
            p["year"][y] += 1; p["taxa"][r["taxa"]] += 1; p["what"][what] += 1
            p["form"][r["description"]] += 1; p["from"][r["country_imp_exp"]] += 1; p["origin"][r["country_origin"]] += 1
            for code, k, ky in ((r["country_origin"], "origin", "oy"), (r["country_imp_exp"], "from", "fy")):
                c = C[code]
                c[k] += 1; c[ky][y] += 1
                if k == "origin":
                    c["taxa"][r["taxa"]] += 1; c["what"][what] += 1; c["ports"][port] += 1
    print(f"LEMIS: {total:,} records read, {seized:,} seized in {len(ships):,} shipments", flush=True)

    # The ports, each looked up once.
    cache_f = OUT / "lemis_ports_placed.json"
    cache = json.loads(cache_f.read_text()) if cache_f.exists() else {}
    for code, q in PORTS.items():
        if code in cache and cache[code].get("asked") == q:
            continue
        try:
            hit = get_json("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({"q": q, "format": "json", "limit": 1}))
        except Exception as e:
            print(f"  {q}: {e}", flush=True)
            hit = []
        cache[code] = {"asked": q, "lon": float(hit[0]["lon"]), "lat": float(hit[0]["lat"]), "found": hit[0]["display_name"]} if hit else {"asked": q}
        time.sleep(1.2)
    cname = words["country"]
    feats, unplaced = [], []
    for code, p in sorted(P.items()):
        n = p["disp"].get("S", 0)
        name = words["port"].get(code, code)
        props = {
            "name": name if code not in PORTS else PORTS[code].replace(", USA", ""),
            "port as LEMIS names it": name,
            "records seized, 2000 to 2014": n,
            "shipments with a seizure": len(p["ships"]),
            "all records declared at this port": sum(p["disp"].values()),
            "what became of them": "; ".join(f"{DISP.get(k, k)} {v:,}" for k, v in p["disp"].most_common()),
            "seized, by year": years(p["year"]),
            "seized, by kind of wildlife": top(p["taxa"], 20),
            "seized most often": top(p["what"], 20),
            "seized, in what form": top(p["form"], 12, words["description"]),
            "seized, shipped from": top(p["from"], 15, cname),
            "seized, country of origin": top(p["origin"], 15, cname),
        }
        at = cache.get(code, {})
        if "lon" in at:
            props["placed at"] = at["found"]
            feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(at["lon"], 5), round(at["lat"], 5)]}, "properties": props})
        else:
            props["why not on the map"] = ("one of the Service's seven regions, not a port" if code.isdigit() else
                                           "LEMIS gives no port" if code not in PORTS else "the town could not be looked up")
            unplaced.append(props)
    countries, no_country = {}, []
    for code, c in sorted(C.items()):
        iso = iso3(code)
        rec_ = {"name": cname.get(code, code), "seized records, wildlife originated here": c["origin"], "seized records, shipped from here": c["from"],
                "every_year": " | ".join(x for x in (
                    f"seized records whose wildlife originated here: {years(c['oy'])}" if c["origin"] else "",
                    f"seized records shipped from here: {years(c['fy'])}" if c["from"] else "",
                    f"originating here, by kind of wildlife: {top(c['taxa'], 20)}" if c["origin"] else "",
                    f"originating here, seized most often: {top(c['what'], 20)}" if c["origin"] else "",
                    f"originating here, seized at: {top(c['ports'], 12, words['port'])}" if c["origin"] else "") if x)}
        if iso and iso not in countries:
            countries[iso] = rec_
        else:
            rec_["LEMIS code"] = code
            no_country.append(rec_)
    OUT.mkdir(exist_ok=True)
    cache_f.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
    (OUT / "lemis_seized_ports.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False, separators=(",", ":")))
    (OUT / "lemis_seized_countries.json").write_text(json.dumps(countries, ensure_ascii=False, separators=(",", ":")))
    (OUT / "lemis_seized_unplaced.json").write_text(json.dumps({"ports": unplaced, "countries": no_country}, ensure_ascii=False, indent=1))
    STAMP.write_text(json.dumps({
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": "https://doi.org/10.5281/zenodo.3565869",
        "licence": (rec["metadata"].get("license") or {}).get("id"), "records": total, "seized_records": seized,
        "seized_shipments": len(ships), "ports_on_the_map": len(feats), "seized_at_ports_on_the_map": sum(f["properties"]["records seized, 2000 to 2014"] for f in feats),
        "ports_not_placed": [u["port as LEMIS names it"] for u in unplaced], "countries": len(countries),
        "country_codes_not_placed": [u["LEMIS code"] for u in no_country],
    }, indent=1, ensure_ascii=False))
    print(f"LEMIS seizures: {len(feats)} ports on the map, {len(unplaced)} kept apart; {len(countries)} countries, {len(no_country)} codes kept apart.")


if __name__ == "__main__":
    main()
