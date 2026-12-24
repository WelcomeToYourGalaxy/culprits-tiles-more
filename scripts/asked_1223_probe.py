#!/usr/bin/env python3
"""
What the sources asked for on 23 December offer, read before any is mapped
(by hand only; the build chat could not open these sites itself):

  Perceptions of Electoral Integrity (Harvard Dataverse): each release's
  files, terms, and the first lines of its country and election tables.
  "Who is the high seas fishing industry?" (Carmine et al. 2020, Mendeley
  Data, CC BY 4.0): every file, saved whole under highseas/source/.
  Zenodo and Figshare: the records for the greenhouse maps, the plastic
  greenhouse map, and the Indigenous lands conversion-risk study.
  UNODC's data portal: whether it answers, and its links.

  probe/asked_1223.json
"""
import json, os, pathlib, re, urllib.parse, urllib.request

OUT = pathlib.Path("probe")
UA = {"User-Agent": "Mozilla/5.0 (Culprits atlas build; welcometoyourgalaxy@gmail.com)"}


def get(url, limit=None, timeout=180, headers=None):
    with urllib.request.urlopen(urllib.request.Request(url, headers=dict(UA, **(headers or {}))), timeout=timeout) as r:
        return (r.read(limit) if limit else r.read()), r.headers.get("Content-Type", ""), r.geturl()


def tried(fn):
    try:
        return fn()
    except Exception as e:
        return {"error": str(e)[:300]}


def dataverse(doi):
    j = json.loads(get(f"https://dataverse.harvard.edu/api/datasets/:persistentId/?persistentId=doi:{doi}")[0])["data"]["latestVersion"]
    title = [f["value"] for f in j["metadataBlocks"]["citation"]["fields"] if f["typeName"] == "title"]
    out = {"title": title, "licence": j.get("license"), "terms": (j.get("termsOfUse") or "")[:1500], "released": j.get("releaseTime"), "files": []}
    for f in j["files"]:
        d = f["dataFile"]
        rec = {"id": d["id"], "name": d["filename"], "size": d.get("filesize"), "type": d.get("contentType"), "restricted": f.get("restricted")}
        if re.search(r"countr|election", d["filename"], re.I) and re.search(r"\.(tab|csv)$", d["filename"], re.I):
            rec["head"] = tried(lambda: get(f"https://dataverse.harvard.edu/api/access/datafile/{d['id']}", limit=6000)[0].decode("utf-8", "replace"))
        out["files"].append(rec)
    return out


def mendeley(key, folder):
    j = json.loads(get(f"https://data.mendeley.com/public-api/datasets/{key}")[0])
    out = {"licence": (j.get("data_licence") or {}).get("short_name"), "files": []}
    dest = pathlib.Path(folder)
    dest.mkdir(parents=True, exist_ok=True)
    for f in j.get("files", []):
        rec = {"name": f["filename"], "size": f["size"]}
        try:
            raw = get(f["content_details"]["download_url"])[0]
            if raw[:200].lstrip().lower().startswith((b"<!doctype html", b"<html")):
                raise RuntimeError("a web page came back in place of the file")
            (dest / f["filename"]).write_bytes(raw)
            rec["saved"] = len(raw)
            if f["filename"].endswith(".csv"):
                rec["head"] = raw[:2500].decode("utf-8", "replace")
        except Exception as e:
            rec["error"] = str(e)[:200]
        out["files"].append(rec)
    return out


def zenodo(q=None, rec=None):
    url = f"https://zenodo.org/api/records/{rec}" if rec else "https://zenodo.org/api/records?size=5&q=" + urllib.parse.quote(q)
    j = json.loads(get(url)[0])
    hits = [j] if rec else j.get("hits", {}).get("hits", [])
    return [{"id": h.get("id"), "title": h.get("metadata", {}).get("title"), "doi": h.get("doi"), "licence": h.get("metadata", {}).get("license"),
             "rights": h.get("metadata", {}).get("access_right"), "about": re.sub(r"<[^>]+>", " ", h.get("metadata", {}).get("description") or "")[:1200],
             "files": [(f.get("key"), f.get("size"), (f.get("links") or {}).get("self")) for f in h.get("files", [])][:60]} for h in hits]


def figshare(q):
    req = urllib.request.Request("https://api.figshare.com/v2/articles/search", data=json.dumps({"search_for": q, "page_size": 5}).encode(),
                                 headers=dict(UA, **{"Content-Type": "application/json"}))
    with urllib.request.urlopen(req, timeout=120) as r:
        return [{"id": a.get("id"), "title": a.get("title"), "doi": a.get("doi"), "url": a.get("url_public_html")} for a in json.loads(r.read())]


def page(url):
    raw, ctype, final = get(url, limit=400000)
    t = raw.decode("utf-8", "replace")
    return {"final": final, "type": ctype, "bytes": len(raw), "title": (re.findall(r"<title>(.*?)</title>", t, re.S | re.I) or [""])[0][:200],
            "links": sorted(set(re.findall(r'href=["\']([^"\']+\.(?:xlsx|csv|zip|json))["\']', t, re.I)))[:80]}


def main():
    if os.environ.get("GITHUB_EVENT_NAME", "workflow_dispatch") != "workflow_dispatch":
        print("asked_1223_probe: by hand only")
        return
    out = {
        "pei": {doi: tried(lambda doi=doi: dataverse(doi)) for doi in ("10.7910/DVN/EDY2V0", "10.7910/DVN/FQ5ECC")},
        "high seas": tried(lambda: mendeley("wpttyfpp9w", "highseas/source")),
        "zenodo greenhouses (Tong et al.)": tried(lambda: zenodo(rec=10907151)),
        "zenodo Global-PCG-10": tried(lambda: zenodo(q='"Global-PCG-10"')),
        "zenodo plastic mulch": tried(lambda: zenodo(q="global plastic mulch farmland map")),
        "zenodo Indigenous lands conversion risk": tried(lambda: zenodo(q="Indigenous Peoples lands industrial development conversion risk Kennedy")),
        "figshare Indigenous lands conversion risk": tried(lambda: figshare("Indigenous Peoples lands threatened industrial development conversion risk")),
        "figshare Global-PCG-10": tried(lambda: figshare("Global-PCG-10 plastic-covered greenhouses")),
        "zenodo pollinator": tried(lambda: zenodo(q="global pollinator threat risk map dataset")),
        "unodc": {u: tried(lambda u=u: page(u)) for u in ("https://data.unodc.org", "https://dataunodc.un.org/dp-wildlife-seizures",
                                                             "https://dataunodc.un.org/dp-cjs-personnel")},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "asked_1223.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps(out, indent=1, ensure_ascii=False)[:6000])


if __name__ == "__main__":
    main()
