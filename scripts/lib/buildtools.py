"""Shared steps for the round 230-231 builds (24 December): install GDAL and
tippecanoe on the runner if missing, download, and turn GeoJSON lines into one
PMTiles archive kept under GitHub's 100 MB file limit by lowering the deepest
zoom until it fits (the shallowest it goes is `min_maxzoom`; below that the
build stops rather than drop features)."""
import os, pathlib, shutil, subprocess, tempfile, urllib.request

LIMIT = 95 * 1024 * 1024
UA = {"User-Agent": "Mozilla/5.0 (Culprits atlas build; welcometoyourgalaxy@gmail.com)"}


def sh(*cmd, **kw):
    print("  $", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], check=True, **kw)


def tools(gdal=True, tippecanoe=True):
    sudo = [] if os.geteuid() == 0 else ["sudo"]
    if gdal and not shutil.which("gdalinfo"):
        sh(*sudo, "apt-get", "update", "-qq")
        sh(*sudo, "apt-get", "install", "-y", "-qq", "gdal-bin", "python3-gdal", "libsqlite3-dev", "zlib1g-dev", "build-essential", "p7zip-full")
    if tippecanoe and not shutil.which("tippecanoe"):
        d = tempfile.mkdtemp()
        sh("git", "clone", "--depth", "1", "https://github.com/felt/tippecanoe.git", d)
        sh("make", f"-j{os.cpu_count() or 2}", cwd=d)
        sh(*sudo, "make", "install", cwd=d)


def download(url, to, timeout=1800):
    to = pathlib.Path(to)
    to.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r, open(to, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
            return to
        except Exception as e:
            print(f"download retry {attempt + 1}: {e}", flush=True)
            if attempt == 3:
                raise


def tile(geojsonl, out, layer, maxzoom=12, min_maxzoom=6, extra=(), extend=True):
    """geojsonl -> out.pmtiles, deepest zoom lowered until under the limit."""
    out = pathlib.Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    for z in range(maxzoom, min_maxzoom - 1, -1):
        tmp = out.with_suffix(".tmp.pmtiles")
        sh("tippecanoe", "-q", "-o", tmp, "--force", "-l", layer, "-Z0", f"-z{z}", "--drop-densest-as-needed",
           *(["--extend-zooms-if-still-dropping"] if extend else []), "--detect-shared-borders", "--simplification=4", "-P", *extra, geojsonl)
        size = tmp.stat().st_size
        print(f"  {out.name} at zoom {z}: {size / 1e6:.1f} MB", flush=True)
        if size <= LIMIT:
            tmp.replace(out)
            return z, size
        tmp.unlink()
    raise SystemExit(f"{out.name}: over {LIMIT / 1e6:.0f} MB even at zoom {min_maxzoom}")
