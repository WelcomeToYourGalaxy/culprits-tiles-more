#!/usr/bin/env python3
"""
Publishes this repository's map data across as many GitHub Pages sites as it
needs, so no site ever reaches GitHub's 10 GB limit (asked 24 December: a
permanent fix, GitHub only, nothing to come back to as the data grows).

How it works
  * The data is cut into units: each top-level folder, or, for a folder over
    3 GB, each thing inside it. Scripts, patches, probes and dot-files are not
    published.
  * Each unit lives on one site: this repository's own site (from its "site"
    branch) or a site of its own, culprits-tiles-shard-1, -2 and so on, each
    under 8.5 GB. Units stay where they are from one run to the next; only
    when a site is over 8.5 GB does its largest unit move, to the site with
    the most room, and only when no site has room is a new one made.
  * shards.json, at the root of this repository's site, says which site holds
    each unit. Every map reads it and asks the right site for each file, so
    the addresses written in the maps never change.
  * Only files that changed are sent, in pushes of at most 1.5 GB (GitHub
    refuses pushes over 2 GB). When a site's history grows past two and a half
    times its data, it is replaced by one fresh copy.

Needs the secret SHARD_TOKEN: a fine-grained token for the WelcomeToYourGalaxy
organisation, all repositories, with Administration, Contents and Pages set to
read and write (to make the shard repositories, push to them and switch on
their sites). Without it the job says so and stops; nothing else changes.

PUBLISH_DRY=1 runs it against local folders (PUBLISH_REMOTE_ROOT) with no
GitHub calls, for testing.
"""
import json, os, pathlib, shutil, subprocess, sys, time, urllib.error, urllib.request

ORG = "WelcomeToYourGalaxy"
HOME_REPO = "culprits-tiles-more"
HOME_BRANCH = "site"
SHARD = "culprits-tiles-shard-{n}"
PAGES = "https://welcometoyourgalaxy.github.io/{repo}/"
CAP = int(float(os.environ.get("PUBLISH_CAP", 8.5e9)))
SPLIT = int(float(os.environ.get("PUBLISH_SPLIT", 3e9)))
BATCH = int(float(os.environ.get("PUBLISH_BATCH", 1.5e9)))
SKIP_TOP = {"scripts", "patches", "probe", "__pycache__"}
DRY = os.environ.get("PUBLISH_DRY") == "1"
REMOTE_ROOT = os.environ.get("PUBLISH_REMOTE_ROOT", "")
TOKEN = os.environ.get("SHARD_TOKEN", "")
WT = pathlib.Path(os.environ.get("PUBLISH_WORKTREE", ".")).resolve()
WORK = pathlib.Path(os.environ.get("PUBLISH_WORK", "/tmp/publish"))
IDENT = {"GIT_AUTHOR_NAME": "culprits-publish", "GIT_AUTHOR_EMAIL": "actions@users.noreply.github.com",
         "GIT_COMMITTER_NAME": "culprits-publish", "GIT_COMMITTER_EMAIL": "actions@users.noreply.github.com"}


def log(*a):
    print(*a, flush=True)


# ---- GitHub ------------------------------------------------------------------
def api(method, path, body=None, ok404=False):
    if DRY:
        return {}
    req = urllib.request.Request("https://api.github.com" + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json",
                                          "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "culprits-publish"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read()
            return json.loads(t) if t else {}
    except urllib.error.HTTPError as e:
        if ok404 and e.code == 404:
            return None
        raise RuntimeError(f"{method} {path}: {e.code} {e.read()[:300]!r}")


def remote_url(repo):
    if DRY:
        return f"{REMOTE_ROOT}/{repo}.git"
    return f"https://x-access-token:{TOKEN}@github.com/{ORG}/{repo}.git"


def ensure_repo(repo):
    if DRY:
        p = pathlib.Path(f"{REMOTE_ROOT}/{repo}.git".replace("file://", ""))
        if not p.exists():
            subprocess.run(["git", "init", "-q", "--bare", str(p)], check=True)
        return
    if api("GET", f"/repos/{ORG}/{repo}", ok404=True) is None:
        log(f"making {repo}")
        # WelcomeToYourGalaxy is a personal account, not an organization: a
        # personal account makes its repos through /user/repos (as the token's
        # owner), an organization through /orgs/{ORG}/repos.
        owner = (api("GET", f"/repos/{ORG}/{HOME_REPO}") or {}).get("owner", {})
        where = "/user/repos" if owner.get("type") == "User" else f"/orgs/{ORG}/repos"
        api("POST", where, {"name": repo, "private": False, "has_issues": False, "has_wiki": False, "has_projects": False,
                                          "description": "Map data for the Culprits atlas and the Welcome to Your Galaxy maps, published by culprits-tiles-more (do not edit by hand)."})
        time.sleep(5)


def ensure_pages(repo, branch):
    if DRY:
        return
    got = api("GET", f"/repos/{ORG}/{repo}/pages", ok404=True)
    src = {"branch": branch, "path": "/"}
    if got is None:
        api("POST", f"/repos/{ORG}/{repo}/pages", {"source": src})
        log(f"{repo}: site switched on, from {branch}")
    elif (got.get("source") or {}).get("branch") != branch or got.get("build_type") != "legacy":
        api("PUT", f"/repos/{ORG}/{repo}/pages", {"build_type": "legacy", "source": src})
        log(f"{repo}: site now published from {branch}")


def repo_kb(repo):
    if DRY:
        return 0
    # A shard repo not made yet has no history (it is made by sync, next).
    return (api("GET", f"/repos/{ORG}/{repo}", ok404=True) or {}).get("size", 0)


# ---- the data ----------------------------------------------------------------
def published_files():
    """Every published file: {path: size}, read from git's own list of the
    working tree so ignored files are left out as git leaves them out."""
    out = subprocess.run(["git", "-C", str(WT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         check=True, capture_output=True).stdout.decode().split("\0")
    files = {}
    for p in out:
        if not p or p.startswith(".") or "/." in p:
            continue
        top = p.split("/", 1)[0]
        if top in SKIP_TOP or "__pycache__" in p:
            continue
        f = WT / p
        if f.is_file():
            files[p] = f.stat().st_size
    return files


def units_of(files):
    tops = {}
    for p, s in files.items():
        if "/" in p:
            t = p.split("/", 1)[0]
            tops[t] = tops.get(t, 0) + s
    units = {}
    for p, s in files.items():
        if "/" not in p:
            u = ""                      # files at the root stay on the home site
        else:
            t, rest = p.split("/", 1)
            u = t if tops[t] <= SPLIT else t + "/" + rest.split("/", 1)[0]
        units.setdefault(u, {"bytes": 0, "files": []})
        units[u]["bytes"] += s
        units[u]["files"].append(p)
    return units


def assign(units, prev):
    """Keep each unit where it was; move the largest off any site over CAP;
    place the rest where there is most room, making a site if none has room."""
    prev_units = (prev or {}).get("units", {})
    sites = list((prev or {}).get("sites", {}).keys()) or ["home"]
    if "home" not in sites:
        sites.insert(0, "home")
    where = {}
    for u in units:
        if u == "":
            where[u] = "home"
        elif u in prev_units:
            where[u] = prev_units[u]
        else:
            parent = u.split("/", 1)[0]
            kids = [s for k, s in prev_units.items() if k.startswith(u + "/")]
            if parent in prev_units:
                where[u] = prev_units[parent]
            elif kids:
                where[u] = max(set(kids), key=kids.count)
            elif not prev:
                where[u] = "home"       # the first run: everything starts at home
    load = lambda s: sum(units[u]["bytes"] for u, w in where.items() if w == s)
    for s in list(sites):
        while load(s) > CAP:
            movable = sorted((u for u, w in where.items() if w == s and u != ""), key=lambda u: -units[u]["bytes"])
            if not movable:
                break
            del where[movable[0]]
    for u in sorted((u for u in units if u not in where), key=lambda u: -units[u]["bytes"]):
        need = units[u]["bytes"]
        room = sorted(((CAP - load(s), s) for s in sites if s != "home" or not prev_units), reverse=True)
        room = [r for r in room if r[0] >= need]
        if room:
            where[u] = room[0][1]
        else:
            n = 1 + max([int(s.split("-")[1]) for s in sites if s.startswith("shard-")] or [0])
            sites.append(f"shard-{n}")
            where[u] = f"shard-{n}"
            if need > CAP:
                log(f"warning: {u} alone is {need / 1e9:.1f} GB, over {CAP / 1e9:.1f} GB; it gets a site of its own")
    return sites, where


def repo_of(site):
    return HOME_REPO if site == "home" else SHARD.format(n=site.split("-")[1])


def branch_of(site):
    return HOME_BRANCH if site == "home" else "main"


# ---- sending -----------------------------------------------------------------
def git(gd, *args, env=None, inp=None, check=True):
    e = dict(os.environ, GIT_DIR=str(gd), GIT_WORK_TREE=str(WT), **IDENT, **(env or {}))
    r = subprocess.run(["git", *args], env=e, input=inp, capture_output=True, check=False)
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args[:3])}: {r.stderr.decode()[-600:]}")
    return r.stdout.decode()


def sync(site, files, extra, fresh=False):
    """Make the site's branch hold exactly `files` (paths in the working tree)
    and `extra` ({path: bytes}), sending only what changed."""
    repo, branch = repo_of(site), branch_of(site)
    ensure_repo(repo)
    gd = WORK / f"{repo}.git"
    url = remote_url(repo)
    if gd.exists():
        shutil.rmtree(gd)
    if True:
        # Blobless: the site's file list without the files themselves; git
        # fetches any it turns out to need. A new site has no branch yet.
        r = subprocess.run(["git", "clone", "-q", "--bare", "--depth", "1", "--filter=blob:none", "--branch", branch, url, str(gd)], capture_output=True)
        if r.returncode:
            subprocess.run(["git", "init", "-q", "--bare", str(gd)], check=True)
            git(gd, "remote", "add", "origin", url)
        else:
            git(gd, "update-ref", "refs/remotes/site", f"refs/heads/{branch}")
    have = git(gd, "rev-parse", "-q", "--verify", "refs/remotes/site", check=False).strip()
    old = {}
    if have and not fresh:
        for line in git(gd, "ls-tree", "-r", "-z", "--full-tree", have).split("\0"):
            if line:
                meta, path = line.split("\t", 1)
                old[path] = meta.split()[2]
    # Hash every file without storing it; store only those that changed.
    paths = sorted(files)
    hashes = git(gd, "hash-object", "--no-filters", "--stdin-paths", inp="\n".join(str(WT / p) for p in paths).encode()).split() if paths else []
    new = dict(zip(paths, hashes))
    for p, data in extra.items():
        new[p] = git(gd, "hash-object", "-w", "--stdin", inp=data).strip()
    changed = [p for p in paths if old.get(p) != new[p]]
    gone = [p for p in old if p not in new]
    if not changed and not gone and not any(old.get(p) != new[p] for p in extra) and have:
        log(f"{repo}: nothing changed")
        return False
    sizes = {p: (WT / p).stat().st_size for p in changed}
    batches, cur, tot = [], [], 0
    for p in changed:
        if cur and tot + sizes[p] > BATCH:
            batches.append(cur)
            cur, tot = [], 0
        cur.append(p)
        tot += sizes[p]
    batches.append(cur)
    log(f"{repo}: {len(changed)} files to send ({sum(sizes.values()) / 1e9:.2f} GB) in {len(batches)} push(es), {len(gone)} to remove")
    state = dict(old)
    for p in gone:
        state.pop(p, None)
    for p in extra:
        state[p] = new[p]
    parent = None if (fresh or not have) else have
    for i, b in enumerate(batches):
        if b:
            git(gd, "hash-object", "-w", "--no-filters", "--stdin-paths", inp="\n".join(str(WT / p) for p in b).encode())
        for p in b:
            state[p] = new[p]
        idx = "".join(f"100644 blob {h}\t{p}\0" for p, h in sorted(state.items()))
        ienv = {"GIT_INDEX_FILE": str(gd / "publish.index")}
        (gd / "publish.index").unlink(missing_ok=True)
        git(gd, "update-index", "-z", "--index-info", env=ienv, inp=idx.encode())
        tree = git(gd, "write-tree", env=ienv).strip()
        msg = f"Publish, part {i + 1} of {len(batches)}"
        commit = git(gd, "commit-tree", tree, *(["-p", parent] if parent else []), "-m", msg).strip()
        force = parent is None
        for attempt in range(4):
            r = subprocess.run(["git", "--git-dir", str(gd), "push", "-q", *(["-f"] if force else []), "origin", f"{commit}:refs/heads/{branch}"],
                               capture_output=True, env=dict(os.environ, **IDENT))
            if r.returncode == 0:
                break
            log(f"{repo}: push {i + 1} failed ({r.stderr.decode()[-300:]}); trying again")
            time.sleep(20 * (attempt + 1))
        else:
            raise RuntimeError(f"{repo}: push {i + 1} failed four times")
        parent = commit
        # Loose copies of what was just sent are not needed again.
        subprocess.run(["git", "--git-dir", str(gd), "prune-packed", "-q"], check=False)
    return True


def main():
    if not DRY and not TOKEN:
        log("SHARD_TOKEN is not set, so nothing is published. See the top of .github/publish.py for the token it needs.")
        return
    WORK.mkdir(parents=True, exist_ok=True)
    files = published_files()
    units = units_of(files)
    # What the last run decided, from the home site itself.
    prev = None
    gd = WORK / "prev.git"
    shutil.rmtree(gd, ignore_errors=True)
    subprocess.run(["git", "init", "-q", "--bare", str(gd)], check=True)
    git(gd, "fetch", "-q", "--depth", "1", remote_url(HOME_REPO), f"+refs/heads/{HOME_BRANCH}:refs/remotes/site", check=False)
    raw = git(gd, "show", "refs/remotes/site:shards.json", check=False)
    try:
        prev = json.loads(raw) if raw.strip() else None
    except ValueError:
        prev = None
    sites, where = assign(units, prev)
    total = sum(u["bytes"] for u in units.values())
    log(f"{len(files)} files, {total / 1e9:.2f} GB, in {len(units)} units, on {len(sites)} site(s)")
    manifest = {"made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "about": "Which site holds each folder of culprits-tiles-more's map data. Read by every map; written by .github/publish.py.",
                "sites": {}, "units": {u: s for u, s in sorted(where.items()) if u}}
    for s in sites:
        b = sum(units[u]["bytes"] for u, w in where.items() if w == s)
        manifest["sites"][s] = {"repo": repo_of(s), "base": PAGES.format(repo=repo_of(s)), "bytes": b}
        log(f"  {s}: {b / 1e9:.2f} GB, {sum(1 for w in where.values() if w == s)} units")
    # Shards first, so files are there before the list points at them; home last.
    for s in [x for x in sites if x != "home"] + ["home"]:
        mine = [p for u, w in where.items() if w == s for p in units[u]["files"]]
        extra = {".nojekyll": b""}
        if s == "home":
            extra["shards.json"] = json.dumps(manifest, indent=1).encode()
        tree_bytes = manifest["sites"][s]["bytes"]
        fresh = repo_kb(repo_of(s)) * 1024 > 2.5 * max(tree_bytes, 1) and s != "home"
        if fresh:
            log(f"{repo_of(s)}: history is over 2.5 times its data; sending a fresh copy")
        sync(s, mine, extra, fresh=fresh)
        ensure_pages(repo_of(s), branch_of(s))
    log("done")


if __name__ == "__main__":
    main()
