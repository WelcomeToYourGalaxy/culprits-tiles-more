#!/usr/bin/env python3
"""Indigenous Peoples' lands threatened by industrial development, country by
country (Kennedy, Fariss et al. 2023, One Earth 6: 1032-1049).

Asked 23 December. The paper's map of Indigenous Peoples' lands (Garnett et
al. 2018) is not public: the authors withhold it "because of its sensitivity"
and take requests by email. What they did publish is their own country-level
results table on Figshare (doi 10.6084/m9.figshare.23654292): each country's
area of Indigenous Peoples' lands, how much of it is under high industrial
development pressure (agriculture, mining, oil and gas, renewables, urban),
the main driver, and their conversion threat, vulnerability (RRC Index) and
conversion risk scores, ranks and classes. Every column is kept.

Three "relative vulnerability" columns are Excel formulas pointing at another
workbook, so they carry no values in the file. They are filled here with the
rule written in the file's own VulnerabilitySummaryData sheet (High below the
lower bound, Low above the upper bound, Moderate between).

Runs once a month in case the authors post a new version.
Writes indigenous/kennedy_countries.json ({ISO3: {...}}) and
indigenous/kennedy_build.json.
"""
import io, json, pathlib, sys, time, urllib.request
from datetime import datetime, timezone

OUT = pathlib.Path("indigenous")
STAMP = OUT / "kennedy_build.json"
ARTICLE = "https://api.figshare.com/v2/articles/23654292"
UA = {"User-Agent": "Mozilla/5.0 (Culprits atlas build; welcometoyourgalaxy@gmail.com)"}
EVERY_DAYS = 30

COLS = {
    "Indigenous Peoples' Lands (IPL) (km2)": "ipl_km2",
    "Total IPL with High Development Pressure (HDP) (km2)": "hdp_km2",
    "Prop IPL with HDP": "share_hdp",
    "Ag HDP on IPL (km2)": "hdp_agriculture_km2",
    "Mining HDP on IPL (km2)": "hdp_mining_km2",
    "Oil Gas HDP on IPL (km2)": "hdp_oilgas_km2",
    "Renewables HDP on IPL (km2)": "hdp_renewables_km2",
    "Urban HDP on IPL (km2)": "hdp_urban_km2",
    "Majority Driver of HDP on IPL": "main_driver",
    "Normalized Mean Conversion Threat Score": "threat",
    "Conversion Threat Rank": "threat_rank",
    "Conversion Threat (NatBreak)": "threat_class",
    "Normalized RRC Index Score": "rrc",
    "RRC Index Rank": "rrc_rank",
    "RRC Index (NatBreak)": "rrc_class",
    "Normalized Rights Score": "rights",
    "Normalized Representation Score": "representation",
    "Normalized Capital Score": "capital",
    "Relative RRC Vulnerability": "rrc_vulnerability",
    "Relative Rights Vulnerability": "rights_vulnerability",
    "Relative Representation Vulnerability": "representation_vulnerability",
    "Relative Capital Vulnerability": "capital_vulnerability",
    "Normalized Conversion Risk Score": "risk",
    "Conversion Risk Rank": "risk_rank",
    "Conversion Risk (NatBreak)": "risk_class",
}
# The VulnerabilitySummaryData row that sets each formula column's bounds.
BOUNDS_ROW = {"rights_vulnerability": "Rights Index",
              "representation_vulnerability": "Representation Index",
              "capital_vulnerability": "Capital Index"}
SCORE_OF = {"rights_vulnerability": "rights",
            "representation_vulnerability": "representation",
            "capital_vulnerability": "capital"}


def due():
    if "--force" in sys.argv or not STAMP.exists():
        return True
    try:
        return time.time() - json.loads(STAMP.read_text())["built_unix"] > EVERY_DAYS * 86400
    except Exception:
        return True


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


def clean(v):
    if v is None:
        return None
    if isinstance(v, str):
        v = v.strip()
        if v == "" or v.startswith("="):
            return None
        return v
    if isinstance(v, float):
        return round(v, 5)
    return v


def main():
    if not due():
        print("Kennedy et al. country table: built recently, nothing to do.")
        return
    try:
        import openpyxl
    except ImportError:
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "openpyxl"], check=True)
        import openpyxl
    meta = json.loads(get(ARTICLE))
    f = next(x for x in meta["files"] if x["name"].lower().endswith(".xlsx"))
    wb = openpyxl.load_workbook(io.BytesIO(get(f["download_url"])), read_only=True, data_only=True)

    bounds = {}
    for row in wb["VulnerabilitySummaryData"].iter_rows(values_only=True):
        if row and isinstance(row[0], str) and isinstance(row[3], (int, float)):
            bounds[row[0].strip()] = (row[3], row[4])

    rows = list(wb["DataTable"].iter_rows(values_only=True))
    head = [str(h).strip() if h else "" for h in rows[0]]
    out = {}
    for r in rows[1:]:
        iso = (r[0] or "").strip() if isinstance(r[0], str) else None
        if not iso or len(iso) != 3 or not iso.isalpha():
            continue
        rec = {"name": r[1]}
        for i, h in enumerate(head):
            if h in COLS:
                rec[COLS[h]] = clean(r[i])
        for key, bname in BOUNDS_ROW.items():
            s = rec.get(SCORE_OF[key])
            if rec.get(key) is None and isinstance(s, (int, float)) and bname in bounds:
                lo, hi = bounds[bname]
                rec[key] = "High" if s < lo else ("Low" if s > hi else "Moderate")
        if isinstance(rec.get("share_hdp"), (int, float)):
            rec["percent_hdp"] = round(rec["share_hdp"] * 100, 1)
        out[iso] = {k: v for k, v in rec.items() if v is not None}

    OUT.mkdir(exist_ok=True)
    (OUT / "kennedy_countries.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    with_land = sum(1 for v in out.values() if "ipl_km2" in v)
    STAMP.write_text(json.dumps({
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "built_unix": int(time.time()),
        "source": "Kennedy, Fariss et al. 2023, One Earth 6: 1032-1049; country table on Figshare",
        "file": f["name"], "figshare": "https://doi.org/10.6084/m9.figshare.23654292",
        "countries": len(out), "countries_with_indigenous_lands_mapped": with_land,
    }, indent=1))
    print(f"Kennedy et al.: {len(out)} countries, {with_land} with Indigenous Peoples' lands mapped.")


if __name__ == "__main__":
    main()
