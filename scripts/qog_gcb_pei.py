#!/usr/bin/env python3
"""Police corruption as people report it (Transparency International's Global
Corruption Barometer) and the integrity of elections as experts judge it
(Electoral Integrity Project's Perceptions of Electoral Integrity), country by
country, from the Quality of Government Institute's copy of each (QoG Standard
Dataset, time series).

Asked 23 December: the Electoral Integrity Project's map, and on 24 December
the Global Corruption Barometer as a second police corruption layer beside
the World Justice Project's. QoG carries the Barometer's country results
(2003 to 2017 editions; TI's own files are not offered for download) and PEI's
index, rating and index type for each election. Every gcb_ and pei_ column
QoG carries is kept, every year, with QoG's own label for it.

QoG's server refused the first tries (24 December), from here and from
GitHub alike (GitHub's machines get "could not connect"), so this runs daily
and tries the newest releases first, then older ones; until one answers it
writes nothing and the rows say not built. A copy downloaded by hand in a
browser works too: python3 scripts/qog_gcb_pei.py --file <path to the CSV>.

Built 25 December from the owner's hand-downloaded January 2026 release. Its
time series carries the Barometer's 2003 to 2013 editions only: how corrupt
people judge the police on a scale of 1 to 5 (gcb_ppol) and the share who
paid the police a bribe (gcb_bpol). The 2015 to 2017 question ("how many
police are involved in corruption": gcb_pcpolmost) is not in it, so the map's
row shades the 1 to 5 score; police_most_pct is still written if a later
release carries that column.

Writes police/gcb.json, elections/pei.json ({ISO3: {...}}) and
police/qog_build.json.
"""
import csv, io, json, pathlib, subprocess, sys, time
from datetime import datetime, timezone

STAMP = pathlib.Path("police/qog_build.json")
EVERY_DAYS = 30
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
LABELS = {
"gcb_bc": "Paid Bribe: Customs — In the past 12 months have you or anyone living in your household paid a bribe in any form to each of the following institutions/organizations? Customs. Share of population answering Yes.",
"gcb_bed": "Paid Bribe: Education System — In the past 12 months have you or anyone living in your household paid a bribe in any form to each of the following institutions/organizations? Education system. Share of population answering Yes.",
"gcb_bel": "Paid Bribe: Electricity — In the past 12 months have you or anyone living in your household paid a bribe in any form to each of the following institutions/organizations? Electricity. Share of population answering Yes.",
"gcb_bgas": "Paid Bribe: Gas Provider — In the past 12 months have you or anyone living in your household paid a bribe in any form to each of the following institutions/organizations? Gas providers. Share of population answering Yes.",
"gcb_bj": "Paid Bribe: Legal System/Judiciary System — In the past 12 months have you or anyone living in your household paid a bribe in any form to each of the following institutions/organizations? Legal system/Judiciary system. Share of population answe ...",
"gcb_bl": "Paid Bribe: Legal System — In the past 12 months have you or anyone living in your household paid a bribe in any form to each of the following institutions/organizations? Legal system. Share of population answering Yes.",
"gcb_bland": "Paid Bribe: Land Services — In the past 12 months have you or anyone living in your household paid a bribe in any form to each of the following institutions/organizations? Land services. Share of population answering Yes.",
"gcb_bmed": "Paid Bribe: Medical Services — In the past 12 months have you or anyone living in your household paid a bribe in any form to each of the following institutions/organizations? Medical services. Share of population answering Yes.",
"gcb_bper": "Paid Bribe: Registry and permit services — In the past 12 months have you or anyone living in your household paid a bribe in any form to each of the following institutions/organizations? Registry and permit services. Share of population answer ...",
"gcb_bpol": "Paid Bribe: Police — In the past 12 months have you or anyone living in your household paid a bribe in any form to each of the following institutions/organizations? Police. Share of population answering Yes.",
"gcb_br": "Total bribery rate, total population — Total bribery rates by country. Total Bribery rate, total population. In percentage.",
"gcb_brcr": "Total bribery rate, contact rate — Total bribery rates by country. Total Contact Rate in percentage.",
"gcb_brnc": "Total bribery rate, no contact rate — Total bribery rates by country. Total Bribery Rate, excluding no contact in percentage.",
"gcb_btax": "Paid Bribe: Tax Revenue — In the past 12 months have you or anyone living in your household paid a bribe in any form to each of the following institutions/organizations? Tax revenue. Share of population answering Yes.",
"gcb_btele": "Paid Bribe: Telephone — In the past 12 months have you or anyone living in your household paid a bribe in any form to each of the following institutions/organizations? Telephone. Share of population answering Yes.",
"gcb_butil": "Paid Bribe: Utilities — In the past 12 months have you or anyone living in your household paid a bribe in any form to each of the following institutions/organizations? Utilities. Share of population answering Yes.",
"gcb_bwat": "Paid Bribe: Water Service Provider — In the past 12 months have you or anyone living in your household paid a bribe in any form to each of the following institutions/organizations? Water service provider. Share of population answering Ye ...",
"gcb_fcbad": "Fight aganist corruption: Badly (% respondents) — Percentage of respondents who answered `Badly' to the following question: How well or badly would you say the current government is handling the following matter: ``fighting corruption in government'' ...",
"gcb_fcwell": "Fight aganist corruption: Well (% respondents) — Percentage of respondents who answered `Well' to the following question: How well or badly would you say the current government is handling the following matter: ``fighting corruption in government''?",
"gcb_orcag": "Feel personally obliged to report corruption: Agree (% respondents) — Percentage of respondents who answered `Agree' to the following question: Would you agree or disagree with the following statement: If I would witness an act of corruption, I would feel personally ob ...",
"gcb_orcdis": "Feel personally obliged to report corruption: Disagree (% respondents) — Percentage of respondents who answered `Disagree' to the following question: Would you agree or disagree with the following statement: If I would witness an act of corruption, I would feel personally ...",
"gcb_pb": "Corruption Perception: Business — To what extent do you perceive the following categories in this country to be affected by corruption? Business. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_pc": "Corruption Perception: Customs — To what extent do you perceive the following categories in this country to be affected by corruption? Customs. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_pcbmost": "Corruption Perception-Business Executives: Most (% respondents) — Percentage of respondents who answered `Most or All' to the following question about Business Executives: How many of the following people do you think are involved in corruption, or haven't you heard ...",
"gcb_pcbsome": "Corruption Perception-Business Executives: Some (% respondents) — Percentage of respondents who answered `Some or None' to the following question about Business Executives: How many of the following people do you think are involved in corruption, or haven't you hear ...",
"gcb_pcgomost": "Corruption Perception-Gov Officials: Most (% respondents) — Percentage of respondents who answered `Most or All' to the following question about Government Officials: How many of the following people do you think are involved in corruption, or haven't you hear ...",
"gcb_pcgosome": "Corruption Perception-Gov Officials: Some (% respondents) — Percentage of respondents who answered `Some or None' to the following question about Government Officials: How many of the following people do you think are involved in corruption, or haven't you hea ...",
"gcb_pcjmost": "Corruption Perception-Judges: Most (% respondents) — Percentage of respondents who answered `Most or All' to the following question about Judges and Magistrates: How many of the following people do you think are involved in corruption, or haven't you he ...",
"gcb_pcjsome": "Corruption Perception-Judges: Some (% respondents) — Percentage of respondents who answered `Some or None' to the following question about Judges and Magistrates: How many of the following people do you think are involved in corruption, or haven't you h ...",
"gcb_pclgcmost": "Corruption Perception-Local Gov Council: Most (% respondents) — Percentage of respondents who answered `Most or All' to the following question about Local government councilors: How many of the following people do you think are involved in corruption, or haven't y ...",
"gcb_pclgcsome": "Corruption Perception-Local Gov Council: Some (% respondents) — Percentage of respondents who answered `Some or None' to the following question about Local government councilors: How many of the following people do you think are involved in corruption, or haven't ...",
"gcb_pclmost": "Corruption Perception-Legislature: Most (% respondents) — Percentage of respondents who answered `Most or All' to the following question about the Members of Parliament or Senators: How many of the following people do you think are involved in corruption, or ...",
"gcb_pclsome": "Corruption Perception-Legislature: Some (% respondents) — Percentage of respondents who answered `Some or None' to the following question about the Members of Parliament or Senators: How many of the following people do you think are involved in corruption, o ...",
"gcb_pcord": "Corruption Perception Change: Decrease (% respondents) — Percentage of respondents who answered `decreased' to the following question: In your opinion, over the past year, has the level of corruption in this country increased, decreased, or stayed the same?",
"gcb_pcori": "Corruption Perception Change: Increase (% respondents) — Percentage of respondents who answered `increased' to the following question: In your opinion, over the past year, has the level of corruption in this country increased, decreased, or stayed the same?",
"gcb_pcpmost": "Corruption Perception-Head of State: Most (% respondents) — Percentage of respondents who answered `Most or All' to the following question about the President or Prime Minister and Officials in his office: How many of the following people do you think are invo ...",
"gcb_pcpolmost": "Corruption Perception-Police: Most (% respondents) — Percentage of respondents who answered `Most or All' to the following question about the Police: How many of the following people do you think are involved in corruption, or haven't you heard enough a ...",
"gcb_pcpolsome": "Corruption Perception-Police: Some (% respondents) — Percentage of respondents who answered `Some or None' to the following question about the Police: How many of the following people do you think are involved in corruption, or haven't you heard enough ...",
"gcb_pcpsome": "Corruption Perception-Head of State: Some (% respondents) — Percentage of respondents who answered `Some or None' to the following question about the President or Prime Minister and Officials in his office: How many of the following people do you think are inv ...",
"gcb_pcrmost": "Corruption Perception-Religious Leaders: Most (% respondents) — Percentage of respondents who answered `Most or All' to the following question about Religious Leaders: How many of the following people do you think are involved in corruption, or haven't you heard e ...",
"gcb_pcrsome": "Corruption Perception-Religious Leaders: Some (% respondents) — Percentage of respondents who answered `Some or None' to the following question about Religious Leaders: How many of the following people do you think are involved in corruption, or haven't you heard ...",
"gcb_pctaxmost": "Corruption Perception-Tax officers: Most (% respondents) — Percentage of respondents who answered `Most or All' to the following question about Tax Officials, like Ministry of Finance officials or Local Government tax collectors: How many of the following peo ...",
"gcb_pctaxsome": "Corruption Perception-Tax officers: Some (% respondents) — Percentage of respondents who answered `Some or None' to the following question about Tax Officials, like Ministry of Finance officials or Local Government tax collectors: How many of the following pe ...",
"gcb_ped": "Corruption Perception: Education — To what extent do you perceive the following categories in this country to be affected by corruption? Education. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_pfcaag": "Can people fight aganist corruption: agree (% respondents) — Percentage of respondents who answered `Agree' to the following question: Would you agree or disagree with the following statement: Ordinary people can make a difference in the fight against corrupti ...",
"gcb_pfcdis": "Can people fight aganist corruption: disagree (% respondents) — Percentage of respondents who answered `Disagree' to the following question: Would you agree or disagree with the following statement: Ordinary people can make a difference in the fight against corru ...",
"gcb_pj": "Corruption Perception: Judiciary/Legal System — To what extent do you perceive the following categories in this country to be affected by corruption? Judiciary/Legal system. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_pmed": "Corruption Perception: Medical Services — To what extent do you perceive the following categories in this country to be affected by corruption? Medical services. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_pmedia": "Corruption Perception: Media — To what extent do you perceive the following categories in this country to be affected by corruption? Media. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_pmil": "Corruption Perception: Military — To what extent do you perceive the following categories in this country to be affected by corruption? Military. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_pngo": "Corruption Perception: NGOs — To what extent do you perceive the following categories in this country to be affected by corruption? NGOs. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_poff": "Corruption Perception: Public Officials/Civil Servants — To what extent do you perceive the following categories in this country to be affected by corruption? Public officials/Civil servants. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_ppa": "Corruption Perception: Political Parties — To what extent do you perceive the following categories in this country to be affected by corruption? Political parties. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_pparl": "Corruption Perception: Parliament — To what extent do you perceive the following categories in this country to be affected by corruption? Parliament. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_pper": "Corruption Perception: Registry and permit services — To what extent do you perceive the following categories in this country to be affected by corruption? Registry and permit services. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_ppol": "Corruption Perception: Police — To what extent do you perceive the following categories in this country to be affected by corruption? Police. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_prel": "Corruption Perception: Religious Bodies — To what extent do you perceive the following categories in this country to be affected by corruption? Religious bodies. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_ptax": "Corruption Perception: Tax Revenue — To what extent do you perceive the following categories in this country to be affected by corruption? Tax revenue. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_putil": "Corruption Perception: Utilities — To what extent do you perceive the following categories in this country to be affected by corruption? Utilities. 1 (Not at all corrupt) - 5 (Extremely corrupt).",
"gcb_sarcag": "Is it socially acceptable to report corruption: agree (% respondents) — Percentage of respondents who answered `Agree' to the following question: Would you agree or disagree with the following statement: In our society it is generally acceptable for people to report a cas ...",
"gcb_sarcdis": "Is it socially acceptable to report corruption: disagree (% respondents) — Percentage of respondents who answered `Disagree' to the following question: Would you agree or disagree with the following statement: In our society it is generally acceptable for people to report a ...",
"gcb_wsdag": "Would spend a whole day in court to give evidence: agree (% respondents) — Percentage of respondents who answered `Agree' to the following question: Would you agree or disagree with the following statement: I would report a case of corruption even if I would have to spend a ...",
"gcb_wsddis": "Would spend a whole day in court to give evidence: disagree (% respondents) — Percentage of respondents who answered `Disagree' to the following question: Would you agree or disagree with the following statement: I would report a case of corruption even if I would have to spen ...",
"pei_eir_1": "Electoral Integrity Rating — The question below is answered in reference to the first election in the given county-year: Overall, how would you rate the integrity of this election on a scale from 1 (very poor) to 10 (very good ...",
"pei_eir_2": "Electoral Integrity Rating, second election in a year — The question below is answered in reference to the second election in the given county-year: Overall, how would you rate the integrity of this election on a scale from 1 (very poor) to 10 (very goo ...",
"pei_eir_3": "Electoral Integrity Rating, third election in a year — The question below is answered in reference to the third election in the given county-year: Overall, how would you rate the integrity of this election on a scale from 1 (very poor) to 10 (very good ...",
"pei_peii_1": "Perception of Electoral Integrity Index — The PEI index is designed to provide an overall summary evaluation of expert perceptions that an election meets international standards and global norms. It is generated at the individual level using ...",
"pei_peii_2": "Perception of Electoral Integrity Index, second election in a year — Electoral Integrity Index, calculated for the second election in a year. The PEI index is designed to provide an overall summary evaluation of expert perceptions that an election meets internationa ...",
"pei_peii_3": "Perception of Electoral Integrity Index, third election in a year — Electoral Integrity Index, calculated for the third election in a year. The PEI index is designed to provide an overall summary evaluation of expert perceptions that an election meets international ...",
"pei_peit": "Perception of Electoral Integrity Index Type — Classification of the PEI Index on five categories. 1. Very Low 2. Low 3. Moderate 4. High 5. Very High"
}


def due():
    if "--force" in sys.argv or not STAMP.exists():
        return True
    try:
        s = json.loads(STAMP.read_text())
        return not s.get("ok") or time.time() - s["built_unix"] > EVERY_DAYS * 86400
    except Exception:
        return True


def releases():
    y = datetime.now(timezone.utc).year
    for yy in range(y + 1, 2022, -1):
        for v in ("jan", "dec"):
            yield f"{v}{str(yy)[2:]}"


def fetch():
    for rel in releases():
        url = f"https://www.qogdata.pol.gu.se/data/qog_std_ts_{rel}.csv"
        for extra in (["-4"], []):
            r = subprocess.run(["curl", "-sSL", *extra, "--retry", "2", "--max-time", "900", "-A", UA,
                                "-e", "https://www.gu.se/en/quality-government/qog-data/data-downloads/standard-dataset",
                                "-o", "/tmp/qog.csv", "-w", "%{http_code}", url], capture_output=True, text=True)
            code = r.stdout.strip()
            print(f"QoG {rel} {' '.join(extra)}: {code} {r.stderr.strip()[:200]}", flush=True)
            if code == "200":
                head = open("/tmp/qog.csv", "rb").read(200)
                if b"cname" in head or b"ccode" in head:
                    return rel, url
            if code == "404":
                break
    return None, None


def num(v):
    try:
        f = float(v)
        return None if f != f else (int(f) if f == int(f) else round(f, 4))
    except (TypeError, ValueError):
        return None


def main():
    if not due():
        print("QoG GCB and PEI: built recently, nothing to do.")
        return
    # QoG refuses connections from GitHub's machines. A copy downloaded by
    # hand in a browser can be read instead:
    #   python3 scripts/qog_gcb_pei.py --file ~/Downloads/qog_std_ts_jan26.csv
    if "--file" in sys.argv:
        src = pathlib.Path(sys.argv[sys.argv.index("--file") + 1]).expanduser()
        import shutil
        shutil.copyfile(src, "/tmp/qog.csv")
        rel, url = src.stem.replace("qog_std_ts_", ""), f"downloaded by hand: {src.name}"
    else:
        rel, url = fetch()
    if not rel:
        # A build made from a copy downloaded by hand stays as it is when the
        # server refuses again (25 December: the owner's copy of jan26).
        try:
            if json.loads(STAMP.read_text()).get("ok") and pathlib.Path("police/gcb.json").exists():
                print("QoG: the server did not answer; the last build is kept.")
                return
        except Exception:
            pass
        STAMP.parent.mkdir(exist_ok=True)
        STAMP.write_text(json.dumps({"ok": False, "tried": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                     "why": "QoG's server did not answer; tried again next run"}, indent=1))
        print("QoG: no release could be downloaded; nothing written.")
        return
    csv.field_size_limit(10 ** 9)
    with open("/tmp/qog.csv", encoding="utf-8", errors="replace", newline="") as f:
        rd = csv.DictReader(f)
        cols = [c for c in rd.fieldnames if c.startswith(("gcb_", "pei_"))]
        out = {"gcb": {}, "pei": {}}
        for row in rd:
            iso = (row.get("ccodealp") or "").strip()
            if len(iso) != 3:
                continue
            y = (row.get("year") or "").strip()
            for c in cols:
                v = num(row.get(c))
                if v is None:
                    continue
                kind = c.split("_", 1)[0]
                rec = out[kind].setdefault(iso, {"name": row.get("cname"), "_y": {}})
                rec["_y"].setdefault(c, {})[y] = v
    for kind, data in out.items():
        for iso, rec in data.items():
            lines = []
            for c, ys in sorted(rec.pop("_y").items()):
                newest = max(ys, key=lambda k: int(k) if k.isdigit() else 0)
                rec[c] = ys[newest]
                rec[c + "_year"] = int(newest) if newest.isdigit() else newest
                lab = LABELS.get(c, c).split(" \u2014 ")[0]
                lines.append(f"{lab}: " + ", ".join(f"{y} {ys[y]}" for y in sorted(ys, reverse=True)))
            rec["every_year"] = " | ".join(lines)
            # The Barometer's bribery figure is a share of people; written as a percentage too.
            # The Barometer's shares are written as percentages too, whichever
            # way QoG stores them (a share of 1 or a percentage).
            for col, key in (("gcb_bpol", "police_bribe_pct"), ("gcb_pcpolmost", "police_most_pct")):
                if kind == "gcb" and col in rec:
                    v = rec[col]
                    rec[key] = round(v * 100, 1) if v <= 1 else v
    pathlib.Path("police").mkdir(exist_ok=True)
    pathlib.Path("elections").mkdir(exist_ok=True)
    pathlib.Path("police/gcb.json").write_text(json.dumps(out["gcb"], ensure_ascii=False, separators=(",", ":")))
    pathlib.Path("elections/pei.json").write_text(json.dumps(out["pei"], ensure_ascii=False, separators=(",", ":")))
    STAMP.write_text(json.dumps({"ok": True, "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                 "built_unix": int(time.time()), "release": rel, "source": url,
                                 "columns": cols, "gcb_countries": len(out["gcb"]), "pei_countries": len(out["pei"]),
                                 "labels": {c: LABELS.get(c) for c in cols}}, indent=1, ensure_ascii=False))
    print(f"QoG {rel}: GCB {len(out['gcb'])} countries, PEI {len(out['pei'])} countries.")


if __name__ == "__main__":
    main()
