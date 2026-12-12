#!/usr/bin/env python3
"""Builds the elevation grid of one region from the source named by its `elevation` key.

The grid is the one intermediate file between an elevation source and what the app gets:
`contours.py` draws the contour lines from it and `relief.py` cuts the relief tiles from it.
It is a GeoTIFF of altitudes in metres, in Web Mercator (EPSG:3857) like both products, so no
second reprojection happens after it. Its pixel is GRID_METERS on the ground at the middle of
the region, never finer than 5 m (ADR 0002 in the OSTIE repository).

Where the named source has no data (LiDAR stops at the border), the grid keeps Copernicus.

Requires GDAL's command-line tools (`apt-get install gdal-bin`) and `numpy`.

Usage: elevation.py REGION_ID GRID.tif
  REGIONS=fixtures-elevation.json   reads the region from another file than regions.json
  ELEVATION_SOURCE=path   reads the source from a local copy (any GDAL raster) instead of its address
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy

COPERNICUS = {
    "attribution": "Copernicus DEM GLO-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, "
    "provided under COPERNICUS by the European Union and ESA; all rights reserved",
    # 30 m of source: a finer grid only makes the upsampled lines smooth.
    "grid_meters": 15,
    "resampling": "cubicspline",
}
SOURCES = {
    "copernicus": COPERNICUS,
    "lidar-lu": {
        "attribution": "LiDAR terrain model, Administration du cadastre et de la topographie, Luxembourg (CC0)",
        "grid_meters": 5,
        "resampling": "average",
        # One cloud-optimised GeoTIFF of the whole country, 50 cm, EPSG:2169: GDAL reads the part and
        # the overview it needs. Dataset: data.public.lu/fr/datasets/lidar-2024-releve-3d-du-territoire-luxembourgeois
        "path": "/vsicurl/https://download.data.public.lu/resources/"
        "bd-l-lidar2024-releve-3d-du-territoire-luxembourgeois/20241223-093912/MNT_Lidar2024.tif",
    },
    "rgealti": {
        "attribution": "RGE ALTI®, IGN (Licence Ouverte Etalab 2.0)",
        "grid_meters": 5,
        "resampling": "average",
    },
}
COPERNICUS_TILE = (
    "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM/"
    "Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM.tif"
)
# The raw altitudes of RGE ALTI from the Géoplateforme's image service, 32-bit floats, Lambert-93.
RGEALTI_WMS = (
    "https://data.geopf.fr/wms-r?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&STYLES=&CRS=EPSG:2154"
    "&LAYERS=ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES&FORMAT=image/x-bil;bits=32"
    "&BBOX={x0},{y0},{x1},{y1}&WIDTH={w}&HEIGHT={h}"
)
# Blocks fetched at once from the service: a public server, so few (3 by default, never more than 4).
DOWNLOADS = 3
MAX_DOWNLOADS = 4
RGEALTI_BLOCK = 4000  # pixels a side; the service refuses more than 5010
RGEALTI_NODATA = -99999
NODATA = -32768
# No land of the sources is lower than this: a lower value in the grid (like the -99999 of the RGE ALTI
# service) is a hole that was not declared as one, and blurred into its neighbours it draws false lines.
LOWEST_METERS = -500
EARTH = 6378137.0
# Past the edge of the grid, the pixels over which the relief tiles go from the edge to one flat altitude.
FLAT_AFTER = 16


STARTED = time.monotonic()


def stamp(message):
    """A line of the build log with the time of day and the minutes since this script started: each step's time is read from the log."""
    print(f"[{time.strftime('%H:%M:%S')} +{(time.monotonic() - STARTED) / 60:5.1f} min] {message}", flush=True)


def downloads():
    """How many blocks to fetch at once: OSTIE_DOWNLOADS, else DOWNLOADS, and at most MAX_DOWNLOADS."""
    return max(1, min(MAX_DOWNLOADS, int(os.environ.get("OSTIE_DOWNLOADS", DOWNLOADS))))


def run(*args, stdin=None):
    done = subprocess.run([str(a) for a in args], capture_output=True, text=True, input=stdin)
    if done.returncode != 0:
        raise SystemExit(f"{args[0]} failed: {done.stderr.strip()}")
    return done.stdout


def region_of(region_id):
    """The region's entry, from regions.json beside this script or from the file named by REGIONS."""
    default = os.path.join(os.path.dirname(os.path.abspath(__file__)), "regions.json")
    with open(os.environ.get("REGIONS", default), encoding="utf-8") as f:
        return next(r for r in json.load(f)["regions"] if r["id"] == region_id)


def bbox_of(region):
    lons = [p[0] for p in region["polygon"]]
    lats = [p[1] for p in region["polygon"]]
    return min(lons), min(lats), max(lons), max(lats)


def mercator(lon, lat):
    return EARTH * math.radians(lon), EARTH * math.asinh(math.tan(math.radians(lat)))


def download(url, path):
    for attempt in range(10):
        try:
            with urllib.request.urlopen(url, timeout=300) as response, open(path, "wb") as f:
                while chunk := response.read(1 << 20):
                    f.write(chunk)
            return True
        except urllib.error.HTTPError as error:
            if error.code in (403, 404):
                return False
            time.sleep(15 * (attempt + 1))
        except OSError:
            time.sleep(15 * (attempt + 1))
    raise SystemExit(f"Could not download {url}")


def whole_block(url, path, size, name):
    """One RGE ALTI block of `size` bytes; returns where it is: `path`, or its place in IGN_CACHE. With IGN_CACHE (a folder that outlives the build, off
    by default) the block is kept there as `name` and taken from there next time; it takes that name only
    once it is whole, so a build killed half-way never leaves a block that would be taken for good."""
    keep = os.environ.get("IGN_CACHE")
    kept = os.path.join(keep, "elevation", name) if keep else path
    if not (keep and os.path.isfile(kept) and os.path.getsize(kept) == size):
        part = kept + ".part" if keep else path
        if keep:
            os.makedirs(os.path.dirname(kept), exist_ok=True)
        if not download(url, part):
            raise SystemExit("The RGE ALTI service refused a block")
        if os.path.getsize(part) != size:
            raise SystemExit(f"The RGE ALTI service did not answer with altitudes: {part}")
        if keep:
            os.replace(part, kept)
    return kept


def copernicus(bbox, folder):
    """The one-degree tiles that cover the box. A tile that does not exist is open sea."""
    west, south, east, north = bbox
    files = []
    for lat in range(math.floor(south), math.floor(north) + 1):
        for lon in range(math.floor(west), math.floor(east) + 1):
            url = COPERNICUS_TILE.format(
                ns="N" if lat >= 0 else "S", lat=abs(lat), ew="E" if lon >= 0 else "W", lon=abs(lon)
            )
            path = os.path.join(folder, f"copernicus_{lat}_{lon}.tif")
            if download(url, path):
                files.append(path)
    return files


def rgealti(bbox, folder):
    """Blocks of 5 m pixels covering the box, each with the small header GDAL needs to place it."""
    west, south, east, north = bbox
    corners = "\n".join(f"{lon} {lat}" for lon in (west, east) for lat in (south, north))
    points = [
        [float(v) for v in line.split()[:2]]
        for line in run("gdaltransform", "-s_srs", "EPSG:4326", "-t_srs", "EPSG:2154", stdin=corners).splitlines()
    ]

    # Pixel centres on multiples of 5 m, where the source has its own values.
    def snap(v, up):
        return (math.ceil((v - 2.5) / 5) if up else math.floor((v - 2.5) / 5)) * 5 + 2.5

    x_min, x_max = snap(min(p[0] for p in points), False), snap(max(p[0] for p in points), True)
    y_min, y_max = snap(min(p[1] for p in points), False), snap(max(p[1] for p in points), True)
    blocks = []
    step = RGEALTI_BLOCK * 5
    y = y_max
    while y > y_min:
        x = x_min
        while x < x_max:
            x1, y0 = min(x + step, x_max), max(y - step, y_min)
            blocks.append((x, y, x1, y0))
            x = x1
        y -= step

    def fetch(block):
        x, y, x1, y0 = block
        w, h = round((x1 - x) / 5), round((y - y0) / 5)
        path = os.path.join(folder, f"rgealti_{x:.0f}_{y:.0f}.bil")
        url = RGEALTI_WMS.format(x0=x, y0=y0, x1=x1, y1=y, w=w, h=h)
        path = whole_block(url, path, w * h * 4, f"rgealti_{x}_{y}_{x1}_{y0}.bil")
        with open(path[:-4] + ".hdr", "w", encoding="ascii") as f:
            f.write(
                f"NROWS {h}\nNCOLS {w}\nNBANDS 1\nNBITS 32\nPIXELTYPE FLOAT\nBYTEORDER I\nLAYOUT BIL\n"
                f"ULXMAP {x + 2.5}\nULYMAP {y - 2.5}\nXDIM 5\nYDIM 5\nNODATA {RGEALTI_NODATA}\n"
            )
        return path

    stamp(f"RGE ALTI: {len(blocks)} blocks of {RGEALTI_BLOCK} x {RGEALTI_BLOCK} pixels, {downloads()} at a time")
    with ThreadPoolExecutor(max_workers=downloads()) as pool:
        files = list(pool.map(fetch, blocks))  # in the order of the blocks, as the warp below takes them
    stamp(f"RGE ALTI: {len(files)} blocks downloaded")
    return files, "EPSG:2154"


def build(region, out):
    name = region["elevation"]
    source = SOURCES[name]
    bbox = bbox_of(region)
    west, south, east, north = bbox
    # Mercator stretches distances by 1 / cos(latitude).
    pixel = source["grid_meters"] / math.cos(math.radians((south + north) / 2))
    x0, y0 = mercator(west, south)
    x1, y1 = mercator(east, north)
    extent = [math.floor(x0 / pixel) * pixel, math.floor(y0 / pixel) * pixel]
    extent += [math.ceil(x1 / pixel) * pixel, math.ceil(y1 / pixel) * pixel]

    def warp(files, resampling, srs=None):
        # The first call makes the file; the next one draws into it where its source has data.
        new = ["-t_srs", "EPSG:3857", "-te", *extent, "-tr", pixel, pixel, "-ot", "Float32", "-dstnodata", NODATA,
               "-co", "COMPRESS=DEFLATE", "-co", "PREDICTOR=3", "-co", "TILED=YES", "-co", "BIGTIFF=YES"]  # fmt: skip
        run(
            "gdalwarp", "-q", "-r", resampling, "-multi", "-wo", "NUM_THREADS=ALL_CPUS", "-wm", "1000",
            *([] if os.path.exists(out) else new), *(["-s_srs", srs] if srs else []), *files, out,
        )  # fmt: skip

    if os.path.exists(out):
        os.remove(out)
    with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(out))) as folder:
        tiles = copernicus(bbox, folder)
        if tiles:
            warp(tiles, COPERNICUS["resampling"])
            stamp(f"Copernicus drawn into the grid ({len(tiles)} tiles)")
        if name != "copernicus":
            # Drawn over Copernicus: only where the finer source has data.
            local = os.environ.get("ELEVATION_SOURCE")
            if local:
                files, srs = [local], None
            elif name == "rgealti":
                files, srs = rgealti(bbox, folder)
            else:
                files, srs = [source["path"]], None
            warp(files, source["resampling"], srs)
            stamp(f"{name} drawn into the grid")
    print(f"{region['id']}: elevation grid from {name}, {source['grid_meters']} m, {os.path.getsize(out) / 1e6:.1f} MB")


def attribution_of(region):
    """The credit to carry in the files made from the region's grid."""
    name = region["elevation"]
    if name == "copernicus":
        return COPERNICUS["attribution"]
    return SOURCES[name]["attribution"] + "; where it has no data: " + COPERNICUS["attribution"]


def filled(meters):
    """The altitudes cut from the grid, with something drawable where the grid has none."""
    rows, columns = meters.shape
    # Past the edge of the grid the tiles repeat its last altitude: a drop to 0 m there would be
    # shaded like a cliff all round the region. Holes inside the grid are open sea: 0 m.
    meters = numpy.where(meters < LOWEST_METERS, NODATA, meters)
    known = meters != NODATA
    r, c = numpy.flatnonzero(known.any(axis=1)), numpy.flatnonzero(known.any(axis=0))
    inside = meters[r[0] : r[-1] + 1, c[0] : c[-1] + 1]
    margins = ((r[0], rows - r[-1] - 1), (c[0], columns - c[-1] - 1))
    padded = numpy.pad(numpy.where(inside == NODATA, 0, inside), margins, mode="edge").astype(numpy.float64)
    # Repeated row by row, an edge whose altitude varies is shaded as stripes far past the region:
    # the padding fades from the edge to the grid's mean altitude, then stays flat (no shading).
    i, j = numpy.ogrid[:rows, :columns]
    out = numpy.maximum(numpy.maximum(r[0] - i, i - r[-1]), numpy.maximum(c[0] - j, j - c[-1]))
    weight = numpy.clip((out - 1) / FLAT_AFTER, 0, 1)
    flat = padded[r[0] : r[-1] + 1, c[0] : c[-1] + 1].mean()
    return padded * (1 - weight) + flat * weight


def relief_tiles(grid, wanted):
    """Altitudes of each wanted tile (z, x, y), cut from the grid: 256 × 256 metres as floats."""
    for z in sorted({t[0] for t in wanted}):
        xs = [t[1] for t in wanted if t[0] == z]
        ys = [t[2] for t in wanted if t[0] == z]
        size = 2 * math.pi * EARTH / 2**z
        left, top = -math.pi * EARTH + min(xs) * size, math.pi * EARTH - min(ys) * size
        columns, rows = (max(xs) - min(xs) + 1) * 256, (max(ys) - min(ys) + 1) * 256
        with tempfile.TemporaryDirectory() as folder:
            raw = os.path.join(folder, "zoom.bil")
            # "average" is the mean of the grid pixels under a tile pixel; when the tile pixel is the
            # finer one, GDAL takes the nearest grid pixel, and the grid is never coarser than its source.
            run(
                "gdalwarp", "-q", "-of", "EHdr", "-ot", "Float32", "-r", "average", "-dstnodata", NODATA,
                "-te", left, top - rows / 256 * size, left + columns / 256 * size, top, "-ts", columns, rows,
                "-multi", "-wo", "NUM_THREADS=ALL_CPUS", grid, raw,
            )  # fmt: skip
            meters = filled(numpy.fromfile(raw, dtype="<f4").reshape(rows, columns))
        for _, x, y in (t for t in wanted if t[0] == z):
            r, c = (y - min(ys)) * 256, (x - min(xs)) * 256
            yield (z, x, y), meters[r : r + 256, c : c + 256]


if __name__ == "__main__":
    build(region_of(sys.argv[1]), sys.argv[2])
