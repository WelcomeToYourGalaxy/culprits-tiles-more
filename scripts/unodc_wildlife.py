#!/usr/bin/env python3
"""Wildlife seized, by world region, 2015 to 2021 (UNODC Data Portal,
Wildlife seizures trends: data_wildlife_trafficking.xlsx).

Asked 23 December (environmental crime, poaching, timber, wildlife); UNODC's
page was down 24 December and back the same evening. UNODC publishes these
seizures only by UN sub-region (country-level seizure records in its World
WISE database are not public), for five products: ivory, rhino horn, rosewood
and dried seahorse in kilograms, and live orchids in number of plants, each
summed over 2015 to 2021, with world totals for each year.

So that the map can show them, each country is given its region's figure,
using the UN's own M49 table of which country is in which region
(unstats.un.org); every country in a region shares one value, and each box
says so and names the region. Every row of the file is kept: the world total
for each year is in every box.

Runs monthly in case UNODC posts a newer file (it reads the file link off the
page). Writes nonhuman/unodc_wildlife.json ({ISO3: {...}}) and
nonhuman/unodc_wildlife_build.json.
"""
import html, io, json, pathlib, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

OUT = pathlib.Path("nonhuman")
STAMP = OUT / "unodc_wildlife_build.json"
PAGE = "https://data.unodc.org/datareport/wildlife-seizures"
M49 = "https://unstats.un.org/unsd/methodology/m49/overview/"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Culprits atlas build (welcometoyourgalaxy@gmail.com)"}
EVERY_DAYS = 30
KEY = {"Ivory": "ivory", "Rhino horn": "rhino_horn", "Rosewood": "rosewood", "Dried seahorse": "seahorse", "Live orchid": "orchids"}


def due():
    if "--force" in sys.argv or not STAMP.exists():
        return True
    try:
        return time.time() - json.loads(STAMP.read_text())["built_unix"] > EVERY_DAYS * 86400
    except Exception:
        return True


def get(url, tries=4):
    for a in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r:
                return r.read()
        except Exception as e:
            if a == tries - 1:
                raise
            print(f"retry {url}: {e}", flush=True)
            time.sleep(30 * (a + 1))


def regions():
    """ISO3 -> (sub-region, intermediate region) from the UN's M49 page."""
    s = get(M49).decode("utf-8", "replace")
    t = s[s.find("downloadTableEN"):]
    cells = lambda r: [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)]
    rows = [cells(r) for r in re.findall(r"<tr[^>]*>(.*?)</tr>", t.split("</table>")[0], re.S)]
    head = rows[0]
    i3, isub, iint, iname = head.index("ISO-alpha3 Code"), head.index("Sub-region Name"), head.index("Intermediate Region Name"), head.index("Country or Area")
    return {r[i3]: (r[isub], r[iint], r[iname]) for r in rows[1:] if len(r) > i3 and len(r[i3]) == 3}


def main():
    if not due():
        print("UNODC wildlife: built recently, nothing to do.")
        return
    try:
        import openpyxl
    except ImportError:
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "openpyxl"], check=True)
        import openpyxl
    page = get(PAGE).decode("utf-8", "replace")
    link = re.search(r'href="([^"]*data_wildlife[^"]*\.xlsx)"', page)
    if not link:
        raise SystemExit("UNODC wildlife: no data file linked on the page")
    url = urllib.parse.urljoin(PAGE, link.group(1))
    ws = openpyxl.load_workbook(io.BytesIO(get(url)), read_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    hi = next(i for i, r in enumerate(rows) if r and r[0] == "geo")
    head = list(rows[hi])
    data = [dict(zip(head, r)) for r in rows[hi + 1:] if r and r[0]]

    by_region, world = {}, {}
    for d in data:
        k = KEY.get(d["taxonomic group"], d["taxonomic group"])
        unit = "plants" if d["unit_measure"] == "Number" else "kg"
        if d["geo"] == "World":
            world.setdefault(d["taxonomic group"].lower(), []).append(f"{d['year']} {d['value']:,.0f} {unit}")
        else:
            by_region.setdefault(d["geo"], {})[k] = d["value"]
            by_region[d["geo"]][k + "_years"] = d["year"]

    m49 = regions()
    out, unmatched = {}, set(by_region)
    for iso, (sub, inter, name) in m49.items():
        reg = sub if sub in by_region else (inter if inter in by_region else None)
        if reg is None and sub == "Latin America and the Caribbean":
            reg = sub
        if reg is None:
            continue
        unmatched.discard(reg)
        rec = {"name": name, "region": reg,
               "about": f"A regional figure: UNODC publishes these seizures only for {reg} as a whole, 2015 to 2021; every country in the region shows the same value."}
        for k, v in by_region[reg].items():
            if not k.endswith("_years"):
                rec[k] = round(v, 2)
        rec["world_each_year"] = " | ".join(f"{g}: " + ", ".join(v) for g, v in world.items())
        out[iso] = rec
    OUT.mkdir(exist_ok=True)
    (OUT / "unodc_wildlife.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    STAMP.write_text(json.dumps({
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "built_unix": int(time.time()),
        "source": url, "rows": len(data), "regions": sorted(by_region), "regions_with_no_country": sorted(unmatched),
        "countries": len(out), "regions_from": M49,
    }, indent=1, ensure_ascii=False))
    print(f"UNODC wildlife: {len(data)} rows, {len(by_region)} regions, {len(out)} countries; unmatched {sorted(unmatched)}")


if __name__ == "__main__":
    main()
