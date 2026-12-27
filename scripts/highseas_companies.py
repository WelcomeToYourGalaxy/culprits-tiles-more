#!/usr/bin/env python3
"""
Who fishes the high seas: the companies behind the vessels (asked 23
December: Carmine et al. 2020, "Who is the high seas fishing industry?", One
Earth 3(6)).

Source: the paper's data on Mendeley Data (doi 10.17632/wpttyfpp9w.1,
CC BY 4.0), saved whole under highseas/source/ (asked_1223_probe.py; read
again from Mendeley here if missing). Its table of fishing vessels that
worked the high seas in 2018 gives each vessel's hours of fishing there
(Global Fishing Watch) and, where the authors could find them, its owner,
corporate actor and main company with that company's country.

Where they are (asked 24 December: geocode the companies, not country
shading): the table gives, for 2,519 vessels, the registered owner's address
as Global Fishing Watch has it. Each address is found in OpenStreetMap
(lib/highseas_geocode.py) and each company is drawn at the addresses of the
owners of its vessels: one point per company and address, so a company whose
vessels are held by owners in three places has three points, each naming the
owner at that address. A point says how closely it was placed (street,
district, town, postcode area or province). Vessels with no address, or an
address not found, are counted in the company's other points' boxes and in
the build record; they are not drawn.

  highseas/companies_points.geojson   the points
  highseas/companies.json        {ISO3: {...}}, by the company's country
  highseas/companies_list.json   every company, ranked, every field kept
  highseas/companies.build.json

Daily: each run looks up addresses not yet found (largest companies first,
within 140 minutes) and rebuilds; the first full pass takes two runs.
"""
import csv, json, pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import nhcommon as nh  # noqa: E402

nh.OUT = pathlib.Path("highseas")
NAME = "companies"
SRC = nh.OUT / "source" / "HS_fishing_vessels_with_corp_actors.csv"
API = "https://data.mendeley.com/public-api/datasets/wpttyfpp9w"
GEAR = {"drifting_longlines": "drifting longlines", "squid_jigger": "squid jigging", "tuna_purse_seines": "tuna purse seines", "trawlers": "trawling",
        "pole_and_line": "pole and line", "set_longlines": "set longlines", "other_purse_seines": "other purse seines", "set_gillnets": "set gillnets",
        "fishing": "fishing, gear not known", "NA": "gear not known"}


def blank(v):
    return v is None or str(v).strip() in ("", "NA", "n/a", "N/A", "na")


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def source_rows():
    if not SRC.exists():
        j = nh.get_json(API)
        f = next(x for x in j["files"] if x["filename"] == SRC.name)
        SRC.parent.mkdir(parents=True, exist_ok=True)
        SRC.write_bytes(nh.get(f["content_details"]["download_url"]))
    with open(SRC, encoding="utf-8", errors="replace", newline="") as fh:
        return list(csv.DictReader(fh))


def main():
    rows = source_rows()
    import highseas_geocode as geo
    hours = {}
    for r in rows:
        a = (r.get("gfw_owner_address") or "").strip()
        if not blank(a):
            hours[a] = hours.get(a, 0) + num(r.get("fishing_hours_HS"))
    hints = {}
    for r in rows:
        a = (r.get("gfw_owner_address") or "").strip()
        if not blank(a):
            hints.setdefault(a, r["gfw_owner_flag"] if not blank(r.get("gfw_owner_flag")) else r.get("flag"))
    cache = geo.main(sorted(hints, key=lambda a: -hours[a]), hints, budget_s=float(__import__("os").environ.get("HIGHSEAS_BUDGET_MIN", "140")) * 60)
    C = nh.Countries()
    companies, unplaced = {}, set()
    for r in rows:
        name = next((r[k].strip() for k in ("main_company", "corporate_actor") if not blank(r.get(k))), None)
        flags = [f.strip() for f in re.split(r"[/,;]", r.get("main_company_flag") or "") if not blank(f)] if name else []
        if not name:
            flags = [r["flag"]] if not blank(r.get("flag")) else []
        key = (name or "(no company found)", tuple(flags))
        c = companies.setdefault(key, {"company": name or "(no company found for these vessels)", "countries": flags, "vessels": 0, "hours": 0.0,
                                       "gear": {}, "flags flown": {}, "ships": [], "actors": set(), "about": set()})
        c["vessels"] += 1
        c["hours"] += num(r.get("fishing_hours_HS"))
        g = GEAR.get(r.get("vessel_class"), r.get("vessel_class"))
        c["gear"][g] = c["gear"].get(g, 0) + 1
        if not blank(r.get("flag")):
            c["flags flown"][r["flag"]] = c["flags flown"].get(r["flag"], 0) + 1
        c["ships"].append({k: r[k] for k in r if not blank(r[k])})
        if not blank(r.get("corporate_actor")):
            c["actors"].add(r["corporate_actor"].strip())
        if name and not blank(r.get("subsidiaries_and_affiliates")):
            c["about"].add(r["subsidiaries_and_affiliates"].strip())
    ranked = sorted(companies.values(), key=lambda c: -c["hours"])
    named = [c for c in ranked if not c["company"].startswith("(")]
    for i, c in enumerate(named):
        c["rank"] = i + 1
    out = {}
    for c in ranked:
        gear = ", ".join(f"{k} ({n})" if len(c["gear"]) > 1 else k for k, n in sorted(c["gear"].items(), key=lambda kv: -kv[1]))
        line = f"{c['vessels']} vessel{'' if c['vessels'] == 1 else 's'}, {c['hours']:,.0f} hours fishing on the high seas in 2018; {gear}"
        if c.get("rank"):
            line = f"ranked {c['rank']} of {len(named)} companies; " + line
        for flag in c["countries"]:
            iso = flag if flag in C.codes else C.by_name(flag)
            if not iso:
                unplaced.add(flag)
                continue
            rec = out.setdefault(iso, {"hours": 0.0, "vessels": 0, "named": 0})
            rec["hours"] += c["hours"]
            rec["vessels"] += c["vessels"]
            rec["named"] += 0 if c["company"].startswith("(") else 1
            rec["x_" + c["company"]] = line
    for rec in out.values():
        rec["hours"] = round(rec["hours"])
        lines = {k: v for k, v in rec.items() if k.startswith("x_")}
        for k in lines:
            del rec[k]
        rec["x_hours_fishing_on_the_high_seas_2018_all_its_companies"] = rec["hours"]
        rec["x_vessels"] = rec["vessels"]
        rec["x_companies_named"] = rec["named"]
        rec.update(sorted(lines.items(), key=lambda kv: -num(re.sub(r"[^\d.]", "", kv[1].split(" hours")[0].split(", ")[-1]))))
    nh.write_json("companies.json", out)
    # The points: one per company and owner address.
    groups, no_addr, not_found = {}, 0, 0
    for c in ranked:
        for v in c["ships"]:
            a = (v.get("gfw_owner_address") or "").strip()
            if blank(a):
                no_addr += 1
                c["_unplaced"] = c.get("_unplaced", 0) + 1
                continue
            g = cache.get(a) or {}
            if not g.get("found"):
                not_found += 1
                c["_unplaced"] = c.get("_unplaced", 0) + 1
                continue
            groups.setdefault((id(c), a), (c, a, g, []))[3].append(v)
    feats = []
    for c, a, g, ships in groups.values():
        hrs = sum(num(v.get("fishing_hours_HS")) for v in ships)
        owners = sorted({re.sub(r"\s*\(EFFECTIVE\b.*$", "", v.get("owner") or v.get("gfw_owner"), flags=re.I).strip() for v in ships if not blank(v.get("owner") or v.get("gfw_owner"))})
        gear = {}
        for v in ships:
            k = GEAR.get(v.get("vessel_class"), v.get("vessel_class"))
            gear[k] = gear.get(k, 0) + 1
        is_named = not c["company"].startswith("(")
        p = {"name": c["company"] if is_named else (owners[0] if owners else c["company"]),
             "company": c["company"] if is_named else "no company found by the study; the vessels' registered owner is named below",
             "company's country, by the study": "/".join(c["countries"]) or None,
             "company's rank among all 1,295 named companies": c.get("rank"),
             "registered owner at this address": "; ".join(owners) or None,
             "address, as given": a,
             "placed at": g.get("place"), "placed to the": g.get("level"),
             "searched for": g.get("matched"), "OpenStreetMap": g.get("osm"),
             "vessels owned from this address": len(ships),
             "hours fishing on the high seas, 2018, these vessels": round(hrs),
             "gear": ", ".join(f"{k} ({n})" for k, n in sorted(gear.items(), key=lambda kv: -kv[1])),
             "flags flown": ", ".join(sorted({v.get("flag") for v in ships if not blank(v.get("flag"))})),
             "vessels": "; ".join(f"{v.get('shipname_norm') or v.get('ssvid')}" + (f" (IMO {v['imo']})" if not blank(v.get("imo")) else "") for v in ships),
             "the company in all: vessels": c["vessels"], "the company in all: hours fishing on the high seas, 2018": round(c["hours"]),
             "the company's vessels not on the map (no address, or address not found)": c.get("_unplaced", 0),
             "subsidiaries and affiliates, by the study": "; ".join(sorted({v["subsidiaries_and_affiliates"] for v in ships if not blank(v.get("subsidiaries_and_affiliates"))})) or None,
             "study's sources": " ".join(sorted({u for v in ships for u in re.findall(r"https?://\S+", (v.get("corporate_actor_source") or "") + " " + (v.get("main_company_and_subsidiaries_source") or ""))}))[:1500] or None,
             "hours": round(hrs),
             "group": "Named company" if is_named else "No company found; registered owner"}
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [g["lon"], g["lat"]]}, "properties": {k: v for k, v in p.items() if v not in (None, "")}})
    feats.sort(key=lambda f: -f["properties"]["hours"])
    nh.write_json("companies_points.geojson", {"type": "FeatureCollection", "features": feats})
    for c in ranked:
        c.pop("_unplaced", None)
        c["actors"], c["about"], c["hours"] = sorted(c["actors"]), sorted(c["about"]), round(c["hours"], 1)
    nh.write_json("companies_list.json", ranked)
    total = sum(num(r.get("fishing_hours_HS")) for r in rows)
    top = named[:100]
    nh.write_stamp(NAME, {"vessels in the table": len(rows), "companies named": len(named), "vessels with no company found": sum(c["vessels"] for c in ranked if c["company"].startswith("(")),
                          "hours fishing on the high seas, all vessels": round(total), "share of those hours by the 100 largest companies": round(sum(c["hours"] for c in top) / total, 3) if total else None,
                          "ten largest": [[c["company"], c["countries"], c["vessels"], round(c["hours"])] for c in named[:10]],
                          "countries": len(out), "not placed": sorted(unplaced),
                          "points": len(feats), "vessels on the map": sum(f["properties"]["vessels owned from this address"] for f in feats),
                          "vessels with no address": no_addr, "vessels whose address was not found (yet)": not_found,
                          "addresses looked up": sum(1 for a in hints if a in cache), "addresses found": sum(1 for a in hints if cache.get(a, {}).get("found")),
                          "addresses still to look up": sum(1 for a in hints if a not in cache),
                          "how closely placed": {lv: sum(1 for a in hints if cache.get(a, {}).get("level") == lv) for lv in ("street address", "district", "town", "postcode area", "county or province")},
                          "failed": not out})


if __name__ == "__main__":
    main()
