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

The companies have no addresses in the data, so they are drawn by country:
each country is shaded by the hours its companies' vessels fished on the high
seas, and its box lists every company with its vessels, hours and gear. A
company the data files under two countries is listed under both. Vessels
with no company found are listed under their flag, as a line of their own.

  highseas/companies.json        {ISO3: {...}}
  highseas/companies_list.json   every company, ranked, every field kept
  highseas/companies.build.json

Built once (a fixed release); HIGHSEAS_REBUILD=1 or a run by hand builds again.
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
    if not nh.due(NAME, None, "HIGHSEAS_REBUILD"):
        return
    rows = source_rows()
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
    for c in ranked:
        c["actors"], c["about"], c["hours"] = sorted(c["actors"]), sorted(c["about"]), round(c["hours"], 1)
    nh.write_json("companies_list.json", ranked)
    total = sum(num(r.get("fishing_hours_HS")) for r in rows)
    top = named[:100]
    nh.write_stamp(NAME, {"vessels in the table": len(rows), "companies named": len(named), "vessels with no company found": sum(c["vessels"] for c in ranked if c["company"].startswith("(")),
                          "hours fishing on the high seas, all vessels": round(total), "share of those hours by the 100 largest companies": round(sum(c["hours"] for c in top) / total, 3) if total else None,
                          "ten largest": [[c["company"], c["countries"], c["vessels"], round(c["hours"])] for c in named[:10]],
                          "countries": len(out), "not placed": sorted(unplaced), "failed": not out})


if __name__ == "__main__":
    main()
