"""Picture squares (PNG map tiles) from class rasters, for maps of where
something is: plastic mulch, greenhouses (round 231, 24 December).

Each source GeoTIFF is read whole, warped by GDAL (through rasterio) onto the
web map's pixel grid at the deepest zoom, keeping in each map pixel the
highest class code any source pixel in it holds (so a field smaller than a map
pixel still shows), and cut into 256-pixel squares. Squares two files both
reach are joined. Each shallower zoom is made from the one below, 2 by 2 map
pixels into 1, again keeping the highest code: so wider out the marks stand
for "some here", larger than the thing itself; the build file says so.

Squares are held compressed in memory; the result is written as PMTiles
archives of whole zoom levels (and, where one zoom alone passes GitHub's
100 MB limit, strips of it west to east), each under LIMIT, listed in order.
"""
import io, json, math, zlib, pathlib
try:
    import numpy as np
except ImportError:  # join() lists files without numpy
    np = None

WORLD = 20037508.342789244
LIMIT = 90 * 1024 * 1024


class Squares:
    def __init__(self, maxzoom, classes):
        """classes: list of (code, hex colour, label); code 0 is empty."""
        self.z = maxzoom
        self.res = 2 * WORLD / (256 * 2 ** maxzoom)
        self.tiles = {}  # (x, y) -> zlib(uint8 256x256)
        self.classes = classes
        self.counts = {}

    def _put(self, store, k, arr):
        if k in store:
            old = np.frombuffer(zlib.decompress(store[k]), np.uint8).reshape(256, 256)
            arr = np.maximum(old, arr)
        store[k] = zlib.compress(np.ascontiguousarray(arr, np.uint8).tobytes(), 3)

    def add(self, path, code_of):
        """code_of: numpy function from the file's values to class codes (0 = nothing)."""
        import rasterio
        from rasterio.warp import reproject, Resampling, transform_bounds
        from rasterio.transform import from_origin
        with rasterio.open(path) as src:
            data = code_of(src.read(1)).astype(np.uint8)
            if not data.any():
                return 0
            for c, n in zip(*np.unique(data[data > 0], return_counts=True)):
                self.counts[int(c)] = self.counts.get(int(c), 0) + int(n)
            l, b, r, t = transform_bounds(src.crs, "EPSG:3857", *src.bounds, densify_pts=21)
            b, t = max(b, -WORLD), min(t, WORLD)
            x0 = math.floor((l + WORLD) / self.res / 256)
            x1 = math.ceil((r + WORLD) / self.res / 256)
            y0 = math.floor((WORLD - t) / self.res / 256)
            y1 = math.ceil((WORLD - b) / self.res / 256)
            w, h = (x1 - x0) * 256, (y1 - y0) * 256
            dst = np.zeros((h, w), np.uint8)
            reproject(data, dst, src_transform=src.transform, src_crs=src.crs,
                      dst_transform=from_origin(-WORLD + x0 * 256 * self.res, WORLD - y0 * 256 * self.res, self.res, self.res),
                      dst_crs="EPSG:3857", resampling=Resampling.max, src_nodata=0, dst_nodata=0)
        n = 0
        for ty in range(y1 - y0):
            for tx in range(x1 - x0):
                sq = dst[ty * 256:(ty + 1) * 256, tx * 256:(tx + 1) * 256]
                if sq.any():
                    self._put(self.tiles, (x0 + tx, y0 + ty), sq)
                    n += 1
        return n

    def pyramid(self):
        levels = {self.z: self.tiles}
        for z in range(self.z - 1, -1, -1):
            up, store = levels[z + 1], {}
            for (x, y), blob in up.items():
                a = np.frombuffer(zlib.decompress(blob), np.uint8).reshape(128, 2, 128, 2).max(axis=(1, 3))
                sq = np.zeros((256, 256), np.uint8)
                ox, oy = (x % 2) * 128, (y % 2) * 128
                sq[oy:oy + 128, ox:ox + 128] = a
                self._put(store, (x // 2, y // 2), sq)
            levels[z] = store
        return levels

    def write(self, out_stem, attribution, name):
        """Writes out_stem.pmtiles (and out_stem.N.pmtiles if needed); returns the file names in order."""
        from PIL import Image
        from pmtiles.tile import zxy_to_tileid, TileType, Compression
        from pmtiles.writer import Writer
        pal = [0, 0, 0]
        for code in range(1, 256):
            hexc = next((c for k, c, _ in self.classes if k == code), "#000000")
            pal += [int(hexc[1:3], 16), int(hexc[3:5], 16), int(hexc[5:7], 16)]
        levels = self.pyramid()

        def png(blob):
            im = Image.fromarray(np.frombuffer(zlib.decompress(blob), np.uint8).reshape(256, 256), "P")
            im.putpalette(pal)
            b = io.BytesIO()
            im.save(b, "PNG", transparency=0)
            return b.getvalue()

        encoded = {z: sorted((zxy_to_tileid(z, x, y), png(blob), x) for (x, y), blob in st.items()) for z, st in levels.items()}
        # Group whole zooms into files under the limit; a zoom too big alone is cut into strips.
        groups, cur, size = [], [], 0
        for z in sorted(encoded):
            zs = sum(len(t[1]) for t in encoded[z])
            if zs > LIMIT:
                if cur:
                    groups.append(cur); cur, size = [], 0
                strip, ss = [], 0
                for t in sorted(encoded[z], key=lambda t: t[2]):
                    if ss + len(t[1]) > LIMIT and strip:
                        groups.append([(z, sorted(strip))]); strip, ss = [], 0
                    strip.append(t); ss += len(t[1])
                if strip:
                    groups.append([(z, sorted(strip))])
                continue
            if size + zs > LIMIT and cur:
                groups.append(cur); cur, size = [], 0
            cur.append((z, encoded[z])); size += zs
        if cur:
            groups.append(cur)
        files = []
        out_stem = pathlib.Path(out_stem)
        out_stem.parent.mkdir(parents=True, exist_ok=True)
        for i, g in enumerate(groups):
            p = out_stem.with_name(out_stem.name + ("" if i == 0 else f".{i}") + ".pmtiles")
            tiles = sorted(t for _, ts in g for t in ts)
            xs = [t[2] for _, ts in g for t in ts]
            with open(p, "wb") as f:
                w = Writer(f)
                for tid, data, _ in tiles:
                    w.write_tile(tid, data)
                zmin, zmax = min(z for z, _ in g), max(z for z, _ in g)
                w.finalize({"tile_type": TileType.PNG, "tile_compression": Compression.NONE,
                            "min_zoom": zmin, "max_zoom": zmax,
                            "min_lon_e7": -1800000000, "min_lat_e7": -850000000, "max_lon_e7": 1800000000, "max_lat_e7": 850000000,
                            "center_zoom": zmin, "center_lon_e7": 0, "center_lat_e7": 0},
                           {"attribution": attribution, "name": name})
            files.append(p.name)
        return files, {z: len(v) for z, v in encoded.items()}


BASE = "https://welcometoyourgalaxy.github.io/culprits-tiles-more/"


def choice(label, folder, files, classes):
    """One chip for the map's raster rows: the first file and all of them, in order."""
    urls = [BASE + str(pathlib.Path(folder) / f) for f in files]
    c = {"label": label, "archive": urls[0], "key": [[h, l] for _, h, l in classes]}
    if len(urls) > 1:
        c["parts"] = urls
    return c
