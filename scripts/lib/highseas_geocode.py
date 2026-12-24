#!/usr/bin/env python3
"""
Where each high seas fishing company is (asked 23 December: geocode the
companies, not country shading).

Carmine et al.'s vessel table gives, for 2,519 of its 3,584 vessels, the
registered owner's address as Global Fishing Watch has it (gfw_owner_address).
Each distinct address is looked up in OpenStreetMap's Nominatim, at most one
request a second. If the whole address finds nothing, the leading parts are
dropped one at a time (a care-of line, a floor, a street) until a place is
found; how much was dropped is kept, so each point says whether it stands on
the street, the district or only the town. A result is kept only if it lies in
the country the address names, when the address names one.

  highseas/geocode_cache.json   every lookup and its answer, so a rerun asks
                                Nominatim only about addresses not seen before
Run by highseas_companies.py, within a time budget; the cache carries what
is done to the next run, so a long first pass finishes over two daily runs.
"""
import json, pathlib, re, sys, time, unicodedata, urllib.parse, urllib.request

CACHE = pathlib.Path("highseas/geocode_cache.json")
UA = {"User-Agent": "Culprits atlas build (welcometoyourgalaxy@gmail.com)"}
try:
    import pycountry
except ImportError:
    pycountry = None
SPECIAL = [(r"TAIWAN|R\.?O\.?C\.?\)|REPUBLIC OF CHINA", "tw"), (r"KOREA,? REPUBLIC|SOUTH KOREA|REPUBLIC OF KOREA|\bKOREA\b(?!.*DEMOCRATIC)", "kr"),
           (r"PEOPLE'?S REPUBLIC|P\.?R\.? ?CHINA|\bCHINA\b", "cn"), (r"\bU\.?S\.?A\.?\b|UNITED STATES", "us"), (r"\bU\.?K\.?\b|UNITED KINGDOM|ENGLAND|SCOTLAND", "gb"),
           (r"RUSSIA", "ru"), (r"VIET ?NAM", "vn"), (r"HONG KONG", "hk"), (r"MAURITIUS", "mu"), (r"SEYCHELLES", "sc"), (r"VANUATU", "vu")]


def plain(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().upper()


def country_of(addr):
    a = plain(addr)
    for pat, cc in SPECIAL:
        if re.search(pat, a):
            return cc
    if pycountry:
        tail = [p.strip() for p in a.split(",") if p.strip()][-2:]
        for part in reversed(tail):
            part = re.sub(r"[^A-Z ]", " ", part).strip()
            for c in pycountry.countries:
                if part and (part == c.name.upper() or part == getattr(c, "common_name", "").upper() or part == c.alpha_3):
                    return c.alpha_2.lower()
    return None


COUNTRYISH = re.compile(r"REPUBLIC|KINGDOM|\(TAIWAN\)|^TAIWAN\b|^CHINA\b|^KOREA|^JAPAN$|^U\.?S\.?A\.?$|^UNITED STATES|^R\.?O\.?C\.?|FEDERATION|^PANAMA$|^SPAIN$|^ESPA.A$|^PERU$|^CHILE$|^ARGENTINA$|^ECUADOR$|^MEXICO$|^VANUATU$|^FIJI$|^KIRIBATI$|^SEYCHELLES$|^MAURITIUS$|^NORWAY$|^PORTUGAL$|^FRANCE$|^CANADA$|^RUSSIA$|^PHILIPPINES$|^INDONESIA$|^VIET ?NAM$", re.I)


def clean(addr):
    a = re.sub(r"\s+", " ", addr).strip(" ,.")
    a = re.sub(r"^C/O[^,]*,\s*", "", a, flags=re.I)
    parts = [p.strip(" .") for p in a.split(",") if p.strip(" .")]
    parts = [p for p in parts if not re.match(r"^(P\.? ?O\.?|POST OFFICE|POSTAL)? ?BOX\b|^(ROOM|RM|SUITE|UNIT|FLAT)\b|^\d+(ST|ND|RD|TH|F)\b.*FLOOR|^\d+F\.?\b|^FLOOR\b|^\d{4,7}\.?$", p, re.I)]
    if pycountry:
        names = {c.name.upper() for c in pycountry.countries} | {getattr(c, "common_name", "").upper() for c in pycountry.countries}
        parts = [p for p in parts if plain(p) not in names]
    parts = [p for p in parts if not COUNTRYISH.search(plain(p))]
    out = []
    for p in parts:                      # "75", "YUGANG ROAD" -> "75 YUGANG ROAD"
        if out and re.fullmatch(r"(NO\.?\s*)?\d+[A-Z-]?", out[-1], re.I):
            out[-1] = out[-1] + " " + p
        else:
            out.append(p)
    return out


def iso2(iso3):
    if not pycountry or not iso3:
        return None
    c = pycountry.countries.get(alpha_3=iso3.strip()[:3].upper())
    return c.alpha_2.lower() if c else None


LEVEL = {**{k: "street address" for k in ("house", "building", "road", "house_number", "place", "plot")},
         **{k: "district" for k in ("suburb", "quarter", "neighbourhood", "city_district", "district", "borough", "city_block", "residential")},
         **{k: "town" for k in ("city", "town", "village", "municipality", "hamlet", "isolated_dwelling", "island")},
         **{k: "county or province" for k in ("county", "state", "province", "region", "state_district")}}


def level(r, q, kept):
    if q.startswith("postal code"):
        return "postcode area"
    if r.get("addresstype") in LEVEL:
        return LEVEL[r["addresstype"]]
    if r.get("category") == "highway":
        return "street address"
    first = plain(q.split(",")[0])
    if re.search(r"DISTRICT|\bQU\b|JIEDAO|TOWNSHIP|\bGU\b|\bKU\b|WARD", first):
        return "district"
    return "street address" if kept >= 3 else "district" if kept == 2 else "town"


def ask(q, cc):
    p = {"q": q, "format": "jsonv2", "limit": 1, "addressdetails": 1, "accept-language": "en", "layer": "address"}
    if cc:
        p["countrycodes"] = cc
    with urllib.request.urlopen(urllib.request.Request("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(p), headers=UA), timeout=60) as r:
        got = json.loads(r.read())
    time.sleep(1.1)
    return got[0] if got else None


def locate(addr, cache, hint=None):
    if addr in cache:
        return cache[addr]
    named = country_of(addr)
    cc = named or iso2(hint)
    parts = clean(addr)
    ans = {"found": False, "country named": named, "country used": cc}
    tries = [", ".join(parts[d:]) for d in range(len(parts))]
    pc = re.search(r"\b(?:CP|C\.P\.|ZIP)?\s?(\d{5})\b", plain(addr))
    for drop, q in enumerate(tries + ([f"postal code {pc.group(1)}"] if pc and cc else [])):
        try:
            if q.startswith("postal code "):
                p = {"postalcode": pc.group(1), "countrycodes": cc, "format": "jsonv2", "limit": 1, "addressdetails": 1}
                with urllib.request.urlopen(urllib.request.Request("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(p), headers=UA), timeout=60) as rr:
                    got = json.loads(rr.read())
                time.sleep(1.1)
                r = got[0] if got else None
            else:
                r = ask(q, cc)
        except Exception as e:
            ans = {"found": False, "error": str(e)[:120]}
            break
        if r and r.get("addresstype") in ("country", "continent", "ocean", "sea"):
            r = None
        if r:
            ans = {"found": True, "lon": round(float(r["lon"]), 5), "lat": round(float(r["lat"]), 5), "matched": q, "parts dropped": drop,
                   "parts given": len(parts), "osm": f"https://www.openstreetmap.org/{r['osm_type']}/{r['osm_id']}" if r.get("osm_type") else None, "kind": f"{r.get('category', '')}/{r.get('type', '')}",
                   "place": r.get("display_name"), "level": level(r, q, len(parts) - drop), "country named": named, "country used": cc}
            break
    cache[addr] = ans
    return ans


def main(addrs=None, hints=None, budget_s=None):
    t0 = time.time()
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    if addrs is None:
        import csv
        with open("highseas/source/HS_fishing_vessels_with_corp_actors.csv", encoding="utf-8", errors="replace") as f:
            hints = {}
            for r in csv.DictReader(f):
                a = r["gfw_owner_address"].strip()
                if a not in ("", "NA"):
                    hints.setdefault(a, r["gfw_owner_flag"] if r["gfw_owner_flag"] not in ("", "NA") else r["flag"])
            addrs = sorted(hints)
    todo = [a for a in addrs if a not in cache or cache[a].get("error")]
    print(f"{len(addrs)} addresses, {len(todo)} to look up", flush=True)
    for i, a in enumerate(todo):
        if budget_s and time.time() - t0 > budget_s:
            print(f"time budget reached; {len(todo) - i} addresses left for the next run", flush=True)
            break
        cache.pop(a, None)
        locate(a, cache, (hints or {}).get(a))
        if i % 25 == 0:
            CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0))
            print(i, sum(v.get("found", False) for v in cache.values()), flush=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0))
    return cache


if __name__ == "__main__":
    main()
