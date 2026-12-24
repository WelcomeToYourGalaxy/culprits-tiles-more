#!/usr/bin/env python3
"""
Vote buying, intimidation, violence and irregularities in national elections,
country by country (asked 23 December).

Source: the V-Dem Dataset, Country-Year Core, newest version the download
page offers (v16, March 2026, when written), CC BY-SA 4.0. Five of V-Dem's
expert-coded election questions, each on its original 0 to 4 scale (the _osp
figures; 0 is the worst answer, 4 the best):

  v2elvotbuy  vote buying            v2elintim  government intimidation
  v2elpeace   other election violence   v2elirreg  other voting irregularities
  v2elfrfair  free and fair, overall

V-Dem codes these only for years with a national election, so each country's
figure is its newest coded election; every coded year is kept in the record.

  elections/vdem.json, elections/vdem.build.json

Monthly; ELECTIONS_VDEM_REBUILD=1 or a run by hand builds at once.
"""
import csv, io, pathlib, re, sys, zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "lib"))
import nhcommon as nh  # noqa: E402

nh.OUT = pathlib.Path("elections")
NAME = "vdem"
PAGE = "https://v-dem.net/data/the-v-dem-dataset/"
ZIP = "https://v-dem.net/media/datasets/V-Dem-CY-Core-v{v}_csv.zip"
FIRST = 16
MEASURES = [("votbuy", "v2elvotbuy", "vote buying"), ("intim", "v2elintim", "government intimidation"),
            ("peace", "v2elpeace", "other election violence"), ("irreg", "v2elirreg", "other voting irregularities"),
            ("frfair", "v2elfrfair", "free and fair overall")]
# V-Dem's own three-letter codes that differ from the map's.
EXTRA = {"XKX": ("XKX", "KOS", "XKO"), "PSE": ("PSE",), "SML": ("SOL", "SML")}


def newest_zip():
    """The newest Core archive: versions upward from FIRST until one is missing."""
    got, v = None, FIRST
    while True:
        try:
            got = (v, nh.get(ZIP.format(v=v), timeout=900))
            print(f"V-Dem Core v{v}: {len(got[1]) / 1e6:.1f} MB", flush=True)
            v += 1
        except Exception as e:
            print(f"V-Dem Core v{v}: {e}", flush=True)
            return got


def main():
    if not nh.due(NAME, 30, "ELECTIONS_VDEM_REBUILD"):
        return
    got = newest_zip()
    if not got:
        nh.write_stamp(NAME, {"failed": True, "why": "no V-Dem Core archive could be read"})
        return
    version, raw = got
    C = nh.Countries()
    z = zipfile.ZipFile(io.BytesIO(raw))
    member = next(n for n in z.namelist() if n.lower().endswith(".csv"))
    csv.field_size_limit(10 ** 9)
    out, unplaced = {}, set()
    with z.open(member) as f:
        for row in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8")):
            code = row["country_text_id"]
            iso = code if code in C.codes else next((c for c in EXTRA.get(code, ()) if c in C.codes), None) or C.by_name(row["country_name"])
            if not iso:
                unplaced.add(row["country_name"])
                continue
            year = int(row["year"])
            for key, col, words in MEASURES:
                v = row.get(col + "_osp")
                if v in (None, "", "NA"):
                    continue
                v = round(float(v), 2)
                rec = out.setdefault(iso, {"name": row["country_name"]})
                rec.setdefault("years_" + key, {})[str(year)] = v
                if year >= rec.get(key + "_year", 0):
                    rec[key + "_year"] = year
                    rec[key] = v
                    rec[f"x_{words}_0_worst_to_4_best"] = v
                    rec[f"x_{words}_election_year"] = year
    nh.write_json("vdem.json", out)
    nh.write_stamp(NAME, {"version": version, "file": member, "countries": len(out),
                          "not placed (no shape on the map)": sorted(unplaced), "failed": not out})


if __name__ == "__main__":
    main()
