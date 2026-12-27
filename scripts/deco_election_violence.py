#!/usr/bin/env python3
"""Deadly election violence, event by event (UCDP Deadly Electoral Conflict
dataset, DECO v1.0: 4,233 events, 1989-2017, CC BY 4.0).

Asked 23 December (election violence); DECO suggested 24 December as the
event-by-event companion to V-Dem's country scores. Every event is kept, with
every DECO field turned from its code into words using DECO's codebook
(version 1.0): who was on each side, whether they had ties to the government
of the day, who started it, who was targeted, which election, before, on or
after polling day, how sure DECO's coders were that it was election-related,
and the deaths by side.

Runs once a month in case UCDP posts a new version (it looks for higher
version numbers first). Writes elections/deco_events.geojson and
elections/deco_build.json; events with no
coordinates are kept whole in elections/deco_unplaced.json.
"""
import csv, io, json, pathlib, sys, time, urllib.request
from datetime import datetime, timezone

OUT = pathlib.Path("elections")
STAMP = OUT / "deco_build.json"
UA = {"User-Agent": "Mozilla/5.0 (Culprits atlas build; welcometoyourgalaxy@gmail.com)"}
EVERY_DAYS = 30
VERSIONS = ["3.0", "2.1", "2.0", "1.1", "1.0"]

VIOLENCE = {"1": "between a government and an armed group (state-based)",
            "2": "between armed groups, neither of them a government (non-state)",
            "3": "an armed group or government killing civilians (one-sided)",
            "4": "violence in civilian protests and other incidents"}
UNCERTAIN = {"0": "low", "1": "some", "2": "high (linked to the election mostly by context)"}
TIES = {"1": "tied to the government of the day", "0": "opposition, or against the government of the day", "-99": "ties unknown"}
PERP = {"1": "side A", "2": "side B", "3": "both sides alike (for example clashes between supporters)", "4": "unclear"}
TARGETS = {"1": "candidates or politicians", "2": "election workers", "3": "voters or party supporters",
           "4": "election-related activists (such as NGO workers)", "5": "election-related protesters",
           "6": "police or soldiers", "7": "insurgents or rebel fighters", "8": "other",
           "9": "civilians not otherwise named", "10": "election material", "11": "journalists",
           "-99": "unknown"}
ELECTION = {"1": "national parliament", "2": "president", "3": "regional or local", "4": "other or unclear",
            "5": "referendum"}
TIMING = {"1": "before polling day", "2": "on polling day", "3": "after polling day", "4": "unclear"}


def due():
    if "--force" in sys.argv or not STAMP.exists():
        return True
    try:
        return time.time() - json.loads(STAMP.read_text())["built_unix"] > EVERY_DAYS * 86400
    except Exception:
        return True


def fetch():
    for v in VERSIONS:
        url = f"https://ucdp.uu.se/downloads/deco/DECO_v.{v}.csv"
        for attempt in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
                    data = r.read()
                if data[:200].lstrip().startswith(b'"id"') or data[:3] == b"\xef\xbb\xbf":
                    return v, url, data.decode("utf-8-sig")
                break
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    break
                time.sleep(5 * (attempt + 1))
            except Exception:
                time.sleep(5 * (attempt + 1))
    raise SystemExit("DECO: no version could be downloaded")


def words(table, raw):
    raw = (raw or "").strip()
    if raw in ("", "NA"):
        return None
    parts = [p.strip() for p in raw.replace(",", ";").split(";") if p.strip()]
    return "; ".join(table.get(p, p) for p in parts)


def num(x):
    try:
        f = float(x)
        return int(f) if f == int(f) else f
    except Exception:
        return None


def main():
    if not due():
        print("DECO: built recently, nothing to do.")
        return
    version, url, text = fetch()
    feats, skipped, unplaced = [], 0, []
    for r in csv.DictReader(io.StringIO(text)):
        lat, lon = num(r.get("latitude")), num(r.get("longitude"))
        if lat is None or lon is None:
            skipped += 1
            unplaced.append(r)
            continue
        side_a = " and ".join(x for x in [r.get("electoral_side_a"), r.get("electoral_side_a_2")] if x and x != "NA")
        side_b = " and ".join(x for x in [r.get("electoral_side_b"), r.get("electoral_side_b_2")] if x and x != "NA")
        p = {
            "name": f"{r['country']}, {r['date_start']}" + (f" to {r['date_end']}" if r["date_end"] != r["date_start"] else ""),
            "people killed (best estimate)": num(r["best"]),
            "lowest and highest estimate": f"{r['low']} to {r['high']}",
            "civilians killed": num(r.get("civilian_deaths")),
            "killed on side A": num(r.get("deaths_a")),
            "killed on side B": num(r.get("deaths_b")),
            "killed, status unknown": num(r.get("unknown")),
            "country": r["country"], "region": r.get("region"), "year": num(r["year"]),
            "kind of violence": VIOLENCE.get(r["type_of_violence"], r["type_of_violence"]),
            "side A (UCDP's name)": r.get("side_a"), "side B (UCDP's name)": r.get("side_b"),
            "side A, kind of actor": side_a or None,
            "side A's ties": TIES.get((r.get("electoral_side_a_inc") or "").strip()),
            "side B, kind of actor": side_b or None,
            "side B's ties": TIES.get((r.get("electoral_side_b_inc") or "").strip()),
            "who started it": words(PERP, r.get("electoral_perpetrator")),
            "who was targeted": words(TARGETS, r.get("electoral_targets")),
            "reported purpose": (r.get("electoral_purpose") or "").replace(";", "; ") or None,
            "election": words(ELECTION, r.get("electoral_type")),
            "when": words(TIMING, r.get("electoral_timing")),
            "how uncertain DECO's coders were that it was election-related": UNCERTAIN.get(r.get("electoral_vio_uncertainty")),
            "conflict (UCDP)": r.get("conflict_name"),
            "source reports": r.get("source_article"),
            "other sources DECO used": r.get("electoral_vio_source") if r.get("electoral_vio_source") not in ("", "NA") else None,
            "DECO event number": num(r["id"]),
            "also in UCDP's main event data (GED)": "yes" if r.get("ucdp_ged") == "1" else "no",
        }
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
                      "properties": {k: v for k, v in p.items() if v not in (None, "")}})
    OUT.mkdir(exist_ok=True)
    (OUT / "deco_events.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats},
                                                        ensure_ascii=False, separators=(",", ":")))
    # Events DECO gives no coordinates for cannot be dots; they are kept whole here.
    (OUT / "deco_unplaced.json").write_text(json.dumps(unplaced, ensure_ascii=False, indent=0))
    STAMP.write_text(json.dumps({
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "built_unix": int(time.time()),
        "source": url, "version": version, "events": len(feats), "events_without_coordinates": skipped,
        "deaths_best_estimate": sum(f["properties"].get("people killed (best estimate)") or 0 for f in feats),
    }, indent=1))
    print(f"DECO v{version}: {len(feats)} events placed, {skipped} without coordinates.")


if __name__ == "__main__":
    main()
