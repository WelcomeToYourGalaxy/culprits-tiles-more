#!/usr/bin/env python3
"""
Water stress now and ahead, country by country (asked 23 December: water
shortage). The map's other Aqueduct rows are the 2015 projections, basin by
basin; this is WRI's newest release.

Source: WRI Aqueduct 4.0 country rankings (Kuzma et al. 2023; CC BY 4.0),
https://files.wri.org/aqueduct/aqueduct-4-0-country-rankings.zip. For each
country: the baseline score (0 to 5) and WRI's label for every indicator and
every weighting it gives (all water use together, homes, industry, irrigation,
livestock, and by population), and water stress in 2030, 2050 and 2080 under
its three futures.

  water/aqueduct_countries.json, water/aqueduct_countries.build.json

Built once (a fixed release); AQUEDUCT_RANKINGS_REBUILD=1 or a run by hand
builds again.
"""
import io, pathlib, sys, zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import nhcommon as nh  # noqa: E402

nh.OUT = pathlib.Path("water")
NAME = "aqueduct_countries"
URL = "https://files.wri.org/aqueduct/aqueduct-4-0-country-rankings.zip"
INDICATORS = {"bws": "water stress", "bwd": "water depletion", "iav": "year to year variability", "sev": "seasonal variability",
              "gtd": "groundwater table decline", "rfr": "river flood risk", "cfr": "coastal flood risk", "drr": "drought risk",
              "ucw": "untreated wastewater", "cep": "coastal eutrophication potential", "udw": "unimproved or no drinking water",
              "usa": "unimproved or no sanitation", "rri": "reputational risk index", "ws": "water stress", "wd": "water depletion"}
WEIGHTS = {"Tot": "all water use", "Dom": "homes", "Ind": "industry", "Irr": "irrigation", "Liv": "livestock", "Pop": "by population", "One": "unweighted"}
FUTURES = {"opt": "optimistic", "bau": "business as usual", "pes": "pessimistic"}


def rows(ws):
    it = ws.iter_rows(values_only=True)
    head = [str(h) for h in next(it)]
    for r in it:
        yield dict(zip(head, r))


def main():
    if not nh.due(NAME, None, "AQUEDUCT_RANKINGS_REBUILD"):
        return
    try:
        import openpyxl
    except ImportError:
        nh.pip("openpyxl")
        import openpyxl
    z = zipfile.ZipFile(io.BytesIO(nh.get(URL, timeout=900)))
    wb = openpyxl.load_workbook(io.BytesIO(z.read(next(n for n in z.namelist() if n.endswith(".xlsx")))), read_only=True)
    C = nh.Countries()
    out, unplaced = {}, set()

    def place(r):
        iso = r["gid_0"] if r["gid_0"] in C.codes else C.by_name(r["name_0"])
        if not iso:
            unplaced.add(r["name_0"])
        return iso

    for r in rows(wb["country_baseline"]):
        iso = place(r)
        if not iso or r["score"] is None or float(r["score"]) < 0:
            continue
        rec = out.setdefault(iso, {"name": r["name_0"], "baseline": [], "ahead": []})
        ind, w = INDICATORS.get(r["indicator_name"], r["indicator_name"]), WEIGHTS.get(r["weight"], r["weight"])
        rec["baseline"].append({"measure": ind, "counted for": w, "score 0 to 5": round(float(r["score"]), 2), "WRI's label": r["label"]})
        if r["indicator_name"] == "bws" and r["weight"] == "Tot":
            rec["bws"] = round(float(r["score"]), 2)
            rec["x_water_stress_score_0_to_5"] = rec["bws"]
            rec["x_water_stress_label"] = r["label"]
        if r["indicator_name"] == "bwd" and r["weight"] == "Tot":
            rec["bwd"] = round(float(r["score"]), 2)
            rec["x_water_depletion_score_0_to_5"] = rec["bwd"]
            rec["x_water_depletion_label"] = r["label"]
        if r["indicator_name"] == "drr" and r["weight"] == "Tot":
            rec["drr"] = round(float(r["score"]), 2)
            rec["x_drought_risk_score_0_to_5"] = rec["drr"]
            rec["x_drought_risk_label"] = r["label"]
    for r in rows(wb["country_future"]):
        iso = place(r)
        if not iso or iso not in out or r["score"] is None or float(r["score"]) < 0:
            continue
        rec = out[iso]
        ind, w = INDICATORS.get(r["indicator_name"], r["indicator_name"]), WEIGHTS.get(r["weight"], r["weight"])
        rec["ahead"].append({"year": r["year"], "future": FUTURES.get(r["scenario"], r["scenario"]), "measure": ind, "counted for": w,
                             "score 0 to 5": round(float(r["score"]), 2), "WRI's label": r["label"]})
        if r["indicator_name"] in ("bws", "ws") and r["weight"] == "Tot" and r["scenario"] == "bau":
            rec[f"bws_{r['year']}"] = round(float(r["score"]), 2)
            rec[f"x_water_stress_{r['year']}_business_as_usual_score_0_to_5"] = round(float(r["score"]), 2)
    out = {k: v for k, v in out.items() if v["baseline"]}
    nh.write_json("aqueduct_countries.json", out)
    nh.write_stamp(NAME, {"countries": len(out), "with a water stress score": sum("bws" in v for v in out.values()),
                          "not placed": sorted(str(x) for x in unplaced), "failed": not out})


if __name__ == "__main__":
    main()
