#!/usr/bin/env python3
"""
Illicit financial flows, the official estimates (asked 23 December).

There is no worldwide map of these yet. The UN's measure (SDG indicator
16.4.1, kept by UNCTAD and UNODC) has estimates for only the countries that
have piloted the method, each for some kinds of flow (trade misinvoicing,
drug trafficking, smuggling of migrants, trafficking in persons). Every
estimate the UN's SDG database holds is copied: series DI_ILL_IN (inward) and
DI_ILL_OUT (outward), millions of current US dollars.

  finance/illicit_flows.json, finance/illicit_flows.build.json

Weekly; ILLICIT_FLOWS_REBUILD=1 or a run by hand builds at once.
"""
import pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import nhcommon as nh  # noqa: E402

nh.OUT = pathlib.Path("finance")
NAME = "illicit_flows"
API = "https://unstats.un.org/sdgapi/v1/sdg/Series/Data?seriesCode={s}&pageSize=10000"
SERIES = (("in", "DI_ILL_IN", "inward"), ("out", "DI_ILL_OUT", "outward"))


def num(v):
    try:
        f = float(v)
        return None if f != f else f
    except (TypeError, ValueError):
        return None


def main():
    if not nh.due(NAME, 7, "ILLICIT_FLOWS_REBUILD"):
        return
    C = nh.Countries()
    out, report, unplaced = {}, {}, set()
    for key, code, words in SERIES:
        j = nh.get_json(API.format(s=code), timeout=180)
        kinds = {c["code"]: c["description"] for d in j.get("dimensions", []) if d["id"] == "Illicit Financial Flows" for c in d["codes"]}
        report[code] = len(j.get("data", []))
        for r in j.get("data", []):
            iso = C.by_m49(r.get("geoAreaCode")) or C.by_name(r.get("geoAreaName"))
            if not iso:
                unplaced.add(r.get("geoAreaName"))
                continue
            rec = out.setdefault(iso, {"name": r.get("geoAreaName"), "estimates": []})
            year = int(float(r.get("timePeriodStart") or 0))
            kind = kinds.get((r.get("dimensions") or {}).get("Illicit Financial Flows"), "")
            v, lo, hi = num(r.get("value")), num(r.get("lowerBound")), num(r.get("upperBound"))
            rec["estimates"].append({"direction": words, "kind of flow": kind, "year": year, "million US dollars": v,
                                     "lowest estimate": lo, "highest estimate": hi, "source": r.get("source"),
                                     "notes": " ".join(r.get("footnotes") or [])})
            # Every estimate as a line of the country's box.
            label = f"x_{words}, {kind.lower()}, {year}, million US dollars"
            if v is not None:
                rec[label] = v
            if lo is not None and hi is not None:
                rec[label + ", range"] = f"{lo:,.0f} to {hi:,.0f}"
            # The figure the map shades by: the largest single estimate of
            # each direction (its value, or the middle of its range).
            mid = v if v is not None else ((lo + hi) / 2 if lo is not None and hi is not None else None)
            if mid is not None and mid >= rec.get(key, -1):
                rec[key] = round(mid, 1)
                rec[f"x_largest_{words}_estimate_million_usd"] = round(mid, 1)
                rec[f"x_largest_{words}_estimate_is_for"] = f"{kind}, {year}"
    for rec in out.values():
        rec["x_estimates_on_record"] = len(rec["estimates"])
        rec["largest"] = max(rec.get("in", 0), rec.get("out", 0))
    nh.write_json("illicit_flows.json", out)
    nh.write_stamp(NAME, {"records read": report, "countries": len(out), "not placed": sorted(x for x in unplaced if x), "failed": not out})


if __name__ == "__main__":
    main()
