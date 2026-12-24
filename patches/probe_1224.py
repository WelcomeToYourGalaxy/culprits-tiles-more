#!/usr/bin/env python3
"""Probe for round 230 (24 Dec): what each new source's download holds.
Writes probe/round230.txt. Changes nothing else."""
import json, os, subprocess, urllib.request, pathlib

UA = "Mozilla/5.0 (X11; Linux x86_64) Culprits atlas build (welcometoyourgalaxy@gmail.com)"
OUT = pathlib.Path("probe/round230.txt"); OUT.parent.mkdir(exist_ok=True)
W = "/tmp/probe230"; os.makedirs(W, exist_ok=True)
log = []

def say(*a):
    s = " ".join(str(x) for x in a); print(s); log.append(s)

def sh(cmd, limit=6000):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=1500)
        return (r.stdout + r.stderr)[:limit]
    except Exception as e:
        return f"ERR {e}"

def get(url, path, limit=None):
    rng = f"-r 0-{limit}" if limit else ""
    return sh(f'curl -sL -A "{UA}" {rng} -o "{path}" -w "%{{http_code}} %{{size_download}}" "{url}"')

def zen(rid):
    try:
        req = urllib.request.Request(f"https://zenodo.org/api/records/{rid}", headers={"User-Agent": UA})
        d = json.load(urllib.request.urlopen(req, timeout=60))
        say(f"## zenodo {rid}: {d['metadata']['title']} | licence {d['metadata'].get('license')}")
        for f in d["files"]:
            say("   ", f["key"], f["size"], f["links"]["self"])
        return d["files"]
    except Exception as e:
        say(f"## zenodo {rid}: ERR {e}"); return []

# 1. QoG standard time series: GCB and PEI columns
say("## QoG", get("https://www.qogdata.pol.gu.se/data/qog_std_ts_jan26.csv", f"{W}/qog.csv"))
say(sh(f"head -1 {W}/qog.csv | tr ',' '\\n' | grep -nE '^\"?(gcb_|pei_|cname|ccodealp|year|ti_|wjp_)' | head -80"))

# 2. Greenhouses (Tong et al. 2024)
for f in zen(10907151):
    say(get(f["links"]["self"], f"{W}/gh.zip"))
    say(sh(f"unzip -l {W}/gh.zip | head -40; unzip -l {W}/gh.zip | tail -3"))
    say(sh(f"cd {W} && unzip -o -q gh.zip -d gh && find gh -type f | head -5 && for x in $(find gh -type f \\( -name '*.tif' -o -name '*.shp' -o -name '*.gpkg' -o -name '*.geojson' \\) | head -2); do gdalinfo $x 2>/dev/null | head -25 || ogrinfo -so -al $x | head -25; done"))
    sh(f"rm -rf {W}/gh {W}/gh.zip")

# 3. Mine polygons (Tang and Werner)
for f in zen(6806817):
    say(get(f["links"]["self"], f"{W}/tang.rar"))
    say(sh(f"7z l {W}/tang.rar | head -30"))
    sh(f"rm -f {W}/tang.rar")

# 4. Mine production (Jasansky et al.)
for f in zen(7369478):
    if f["key"].endswith(".zip"):
        say(get(f["links"]["self"], f"{W}/jas.zip"))
        say(sh(f"unzip -l {W}/jas.zip"))
        say(sh(f"cd {W} && unzip -o -q jas.zip -d jas && for c in $(find jas -name '*.csv' | head -14); do echo \"-- $c\"; head -3 $c; wc -l < $c; done"))

# 5. Plastic mulch, Germany
for f in zen(14055243):
    pass

# 6. Plastic mulch, Northeast China: find its data record
for u in ["https://api.crossref.org/works/10.1038/s41597-026-07400-2"]:
    try:
        d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=60))["message"]
        say("## NE China mulch:", d.get("title"), d.get("license", [{}])[0].get("URL"))
        for r in d.get("reference", []):
            t = json.dumps(r)
            if any(k in t.lower() for k in ["zenodo", "figshare", "doi.org/10.5281", "10.6084", "scidb", "10.57760", "dryad"]):
                say("   ref:", t[:400])
    except Exception as e:
        say("## NE China mulch: ERR", e)
say(sh(f'curl -sL -A "{UA}" https://www.nature.com/articles/s41597-026-07400-2 | grep -oE "https?://[^\\" <]*(zenodo|figshare|scidb|10\\.5281|10\\.6084|10\\.57760)[^\\" <]*" | sort -u | head'))

# 7. UNODC data portal: police personnel and wildlife seizures
for slug in ["criminal-justice-personnel", "cjs-personnel", "cjs-police-personnel", "wildlife-seizures"]:
    say(f"## UNODC {slug}", get(f"https://data.unodc.org/datareport/{slug}?submitted=1&download=csv", f"{W}/u.csv"))
    say(sh(f"head -c 600 {W}/u.csv; echo; wc -l < {W}/u.csv"))
say(sh(f'curl -sL -A "{UA}" https://data.unodc.org/datareport/wildlife-seizures | grep -oE "(href|action|value)=\\"[^\\"]*\\"" | grep -iE "download|unit|indicator|dimension|year|csv|xlsx" | sort -u | head -40'))
say(sh(f'curl -sL -A "{UA}" https://data.unodc.org/ | grep -oE "href=\\"/datareport/[^\\"]+\\"" | sort -u'))

# 8. IMF spending by function (DBnomics copy)
say(sh('curl -s "https://api.db.nomics.world/v22/series/IMF/GFSCOFOG?limit=3&observations=1&q=public%20order" | head -c 3000'))

OUT.write_text("\n".join(log) + "\n")
