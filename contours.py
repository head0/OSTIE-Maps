#!/usr/bin/env python3
"""Builds the contours file of one region from its elevation grid: vector tiles in one PMTiles file.

Format: docs/formats/contours-file.md in the OSTIE repository. One layer, `contours`; each line has
`ele` (metres) and `index` (true every 50 m). Zooms 11 to 14; below zoom 13 only the index lines.
From the sources of FINE_SOURCES, zoom 14 also has a line every 5 m (version 2 of the format).

Requires GDAL's command-line tools and tippecanoe (`apt-get install gdal-bin tippecanoe`),
and `pip install pmtiles`.

Usage: contours.py REGION_ID GRID.tif OUT.pmtiles
"""
import gzip
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer

import elevation
import strips

FORMAT = "ostie-contours"
LAYER = "contours"
INTERVAL = 10
INDEX_EVERY = 50
# Sources fine enough for a line every FINE_INTERVAL metres, drawn at the finest zoom only (D-49).
FINE_SOURCES = ("lidar-lu", "rgealti")
FINE_INTERVAL = 5
MIN_ZOOM = 11
MAX_ZOOM = 14
# From this zoom every line is drawn; below, only the index lines (the others would touch).
ALL_LINES_ZOOM = 13
# The grid is blurred over this many metres before the lines are drawn: a contour that follows every
# pixel of a 5 m grid is jagged and full of specks no 1:25,000 map shows.
SMOOTH_METERS = 15
# Points closer than this to the line they leave are dropped: invisible at zoom 14, a third of the size.
SIMPLIFY_METERS = 1.5
# A closed line shorter than this is a bump or a hole a few metres wide: noise at 1:25,000.
MIN_LENGTH_METERS = 60
LOWEST_METERS = elevation.LOWEST_METERS
# The grid is contoured in strips of this many rows, a few at a time, so that no process holds the whole
# region; each strip also reads OVERLAP_ROWS more on both sides, more than the blur reaches (3 pixels).
STRIP_ROWS = 5000
# ... and never more than this many pixels: a strip takes about 20 bytes a pixel in gdal_contour (measured on
# Luxembourg: 1.6 GB for 85 million pixels; Grand Est strips of 295 million pixels ran the runner out of memory).
STRIP_PIXELS = 60_000_000
OVERLAP_ROWS = 8
# Memory a strip of STRIP_PIXELS takes (for the number of strips run at once) and a ceiling.
WORKER_GB = 1.5
MAX_WORKERS = 8


def blurred(grid, folder, pixel_meters):
    """The grid seen through a Gaussian blur, as a GDAL virtual file: nothing is copied."""
    sigma = SMOOTH_METERS / 2 / pixel_meters
    radius = max(1, math.ceil(2 * sigma))
    weights = [math.exp(-(i * i) / (2 * sigma * sigma)) for i in range(-radius, radius + 1)]
    weights = [w / sum(weights) for w in weights]
    vrt = os.path.join(folder, "blurred.vrt")
    elevation.run("gdal_translate", "-q", "-of", "VRT", os.path.abspath(grid), vrt)
    with open(vrt, encoding="utf-8") as f:
        text = f.read()
    # Any value below the ground (like the -99999 of the RGE ALTI service) becomes the grid's no-data
    # value, which the blur leaves out; without it the blur makes a slope down to that value and every
    # level on the way is drawn as a line along the edge.
    ground = (
        # No <NODATA> element: with it, GDAL 3.8 leaves the declared holes as zeros in the blur.
        f"<LUT>-1e9:{elevation.NODATA},{LOWEST_METERS - 0.01}:{elevation.NODATA},{LOWEST_METERS}:{LOWEST_METERS},1e9:1e9</LUT>"
    )
    kernel = (
        ground + f'<Kernel normalized="1"><Size>{len(weights)}</Size>'
        f'<Coefs>{" ".join(f"{w:.6f}" for w in weights)}</Coefs></Kernel>'
    )
    # The same weights along x then y (GDAL does this for a one-row kernel) make the round blur.
    text = text.replace("<SimpleSource>", "<KernelFilteredSource>").replace(
        "</SimpleSource>", kernel + "</KernelFilteredSource>"
    )
    # GeoJSON text sequences are in degrees when the raster says what its coordinates are, and stay in
    # metres when it does not: the blurred grid forgets its projection (ogr2ogr is told it below).
    text = re.sub(r"<SRS[^>]*>.*?</SRS>", "", text, flags=re.S)
    with open(vrt, "w", encoding="utf-8") as f:
        f.write(text)
    return vrt


def workers():
    """How many strips to contour at once: OSTIE_WORKERS, else what the cores and the free memory allow."""
    if "OSTIE_WORKERS" in os.environ:
        return max(1, int(os.environ["OSTIE_WORKERS"]))
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            free_gb = int(next(line for line in f if line.startswith("MemAvailable")).split()[1]) / 1e6
    except (OSError, StopIteration):
        free_gb = 8  # not Linux: a plain default
    return max(1, min(os.cpu_count() or 1, MAX_WORKERS, int(free_gb / WORKER_GB)))


def contour_strip(job):
    """Contours one strip; returns its whole lines (a file, as written by GDAL), where the runs cut at a seam are
    (in another file: [(elevation, first vertex, last vertex, cut at the start, cut at the end, offset in it)])
    and how many whole lines there are. The vertices of the cut runs never travel back to the parent: on Grand Est
    they were 22 to 25 GB of Python tuples."""
    k, strip, bounds, vrt, first, last, width, interval, folder = job
    window = os.path.join(folder, f"strip{k}.tif")
    raw = os.path.join(folder, f"strip{k}.geojsons")
    whole = os.path.join(folder, f"whole{k:04d}.geojsons")
    seam = os.path.join(folder, f"cut{k:04d}.jsonl")
    # The window holds the blurred pixels, not a VRT: when it is the whole grid (one strip, a small area), GDAL (3.8)
    # copies the blurred VRT with its kernel read past its end: wrong lines, not the same at each run.
    elevation.run("gdal_translate", "-q", "-mo", "AREA_OR_POINT=Area", "-srcwin", 0, first, width, last - first, vrt, window)
    elevation.run("gdal_contour", "-q", "-i", interval, "-a", "ele", "-f", "GeoJSONSeq", window, raw)
    cut, count = [], 0
    with open(raw, encoding="utf-8") as lines, open(whole, "w", encoding="utf-8") as out, open(seam, "wb") as runs_out:
        for line in lines:
            feature = json.loads(line.lstrip("\x1e"))
            ele = feature["properties"]["ele"]
            if ele < LOWEST_METERS:
                continue
            points = [tuple(p) for p in feature["geometry"]["coordinates"]]
            low, high = min(points, key=lambda p: p[1]), max(points, key=lambda p: p[1])
            if strips.owner(bounds, low) == strip == strips.owner(bounds, high):
                out.write(line.lstrip("\x1e"))  # all of it is this strip's
                count += 1
            elif strips.owner(bounds, low) <= strip <= strips.owner(bounds, high):
                for run, cut_start, cut_end in strips.runs(bounds, strip, points):
                    if cut_start or cut_end:
                        cut.append((ele, run[0], run[-1], cut_start, cut_end, runs_out.tell()))
                        runs_out.write(json.dumps(run).encode("ascii") + b"\n")
                    else:
                        out.write(json.dumps(strip_feature(ele, run)) + "\n")
                        count += 1
    os.remove(raw)
    os.remove(window)
    return whole, seam, cut, count


def strip_feature(ele, points):
    return {"type": "Feature", "properties": {"ele": ele}, "geometry": {"type": "LineString", "coordinates": points}}


def contour_files(grid, folder, stretch, interval, rows=None):
    """GeoJSONSeq files, in Mercator metres, that together hold every contour line of the grid once.

    The grid is cut in strips of about `rows` rows, contoured a few at a time, and the lines that cross
    a seam are put back together (strips.py): the same lines as one pass over the whole grid.
    """
    info = json.loads(elevation.run("gdalinfo", "-json", grid))
    width, height = info["size"]
    origin, pixel_y = info["geoTransform"][3], info["geoTransform"][5]
    vrt = blurred(grid, folder, info["geoTransform"][1] / stretch)
    count = max(1, round(height / (rows or STRIP_ROWS)), 0 if rows else -(-width * height // STRIP_PIXELS))
    edges = [round(i * height / count) for i in range(count + 1)]  # rows, from the top
    # y where a strip ends and the next begins, ascending: the strip at the top is the last one.
    bounds = [origin + edges[i] * pixel_y for i in range(count - 1, 0, -1)]
    jobs = []
    for k in range(count):
        first, last = max(0, edges[k] - OVERLAP_ROWS), min(height, edges[k + 1] + OVERLAP_ROWS)
        jobs.append((k, count - 1 - k, bounds, vrt, first, last, width, interval, folder))
    at_once = min(workers(), count)
    elevation.stamp(f"contours: {count} strips of about {height // count} rows, {at_once} at a time")
    with ProcessPoolExecutor(max_workers=at_once) as pool:
        done = list(pool.map(contour_strip, jobs))
    elevation.stamp(f"contours: {sum(n for *_, n in done)} whole lines, {sum(len(c) for _, _, c, _ in done)} runs to join")
    files = [whole for whole, *_ in done]
    cut = [(ele, first, last, cut_start, cut_end, (k, offset))
           for k, (_, _, runs, _) in enumerate(done) for ele, first, last, cut_start, cut_end, offset in runs]
    if cut:
        joined = os.path.join(folder, "joined.geojsons")
        seams = [open(seam, "rb") for _, seam, _, _ in done]  # one run is read when its line is joined
        try:
            def load(ref):
                seams[ref[0]].seek(ref[1])
                return [tuple(p) for p in json.loads(seams[ref[0]].readline())]

            with open(joined, "w", encoding="utf-8") as f:
                for ele, points in strips.stitch_refs(cut, load):
                    f.write(json.dumps(strip_feature(ele, points)) + "\n")
        finally:
            for f in seams:
                f.close()
        if strips.stitch.alone:
            raise SystemExit(f"{strips.stitch.alone} runs cut at a seam have no other half, e.g. {strips.stitch.lonely[:3]}")
        files.append(joined)
    for _, seam, _, _ in done:
        os.remove(seam)
    return files


def finish(job):
    """One file of contour lines in Mercator metres -> a file of GeoJSON features in degrees: reprojected,
    simplified, short lines dropped, the attributes of the format. Returns its path, or None if it is empty."""
    path, stretch = job
    if os.path.getsize(path) == 0:
        os.remove(path)
        return None
    # The grid is in Mercator metres, `stretch` times longer than metres on the ground.
    layer = os.path.splitext(os.path.basename(path))[0]
    done = path + ".features"
    ogr = subprocess.Popen(
        ["ogr2ogr", "-f", "GeoJSONSeq", "/vsistdout/", path, "-s_srs", "EPSG:3857", "-t_srs", "EPSG:4326",
         "-simplify", str(SIMPLIFY_METERS * stretch), "-lco", "COORDINATE_PRECISION=6",
         "-dialect", "SQLite", "-sql",
         f"SELECT ele, geometry FROM {layer} WHERE ST_Length(geometry) >= {MIN_LENGTH_METERS * stretch}"],
        stdout=subprocess.PIPE, text=True,
    )  # fmt: skip
    with open(done, "w", encoding="utf-8") as out:
        for line in ogr.stdout:
            feature = json.loads(line.lstrip("\x1e"))
            ele = round(feature["properties"]["ele"])
            feature["properties"] = {"ele": ele, "index": ele % INDEX_EVERY == 0}
            out.write(json.dumps(feature, separators=(",", ":")) + "\n")
    if ogr.wait() != 0:
        raise SystemExit("ogr2ogr failed")
    os.remove(path)
    return done


def lines(grid, folder, stretch, interval):
    """Contour lines as (elevation, GeoJSON feature text), one by one, with the attributes of the format."""
    files = contour_files(grid, folder, stretch, interval)
    # The files are finished a few at a time, as the strips were drawn: this is the longest step on a large region.
    with ProcessPoolExecutor(max_workers=max(1, min(workers(), len(files)))) as pool:
        for done in pool.map(finish, [(path, stretch) for path in files]):
            if done is None:
                continue
            with open(done, encoding="utf-8") as f:
                for line in f:
                    yield int(line.rsplit('"ele":', 1)[1].split(",", 1)[0]), line
            os.remove(done)


def build(region, grid, out):
    west, south, east, north = elevation.bbox_of(region)
    stretch = 1 / math.cos(math.radians((south + north) / 2))
    with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(out))) as folder:
        # One pass per set of lines, because tippecanoe cannot keep a line out of the low zooms by its
        # attributes. Each pass: its zooms, and the step its lines are multiples of.
        interval = INTERVAL
        plan = [("index", MIN_ZOOM, ALL_LINES_ZOOM - 1, INDEX_EVERY), ("all", ALL_LINES_ZOOM, MAX_ZOOM, INTERVAL)]
        if region["elevation"] in FINE_SOURCES:
            interval = FINE_INTERVAL
            # Its tiles replace those of the pass above at MAX_ZOOM. That pass still goes to MAX_ZOOM:
            # tippecanoe rounds lines according to its last zoom, and zoom 13 must not move (D-49).
            plan.append(("fine", MAX_ZOOM, MAX_ZOOM, FINE_INTERVAL))
        # Nothing is dropped to fit a size limit: a missing contour is a wrong map.
        passes = []
        for name, low, high, step in plan:
            tiles = os.path.join(folder, name)
            process = subprocess.Popen(
                ["tippecanoe", "--quiet", "--output-to-directory", tiles, "--layer", LAYER,
                 "--minimum-zoom", str(low), "--maximum-zoom", str(high),
                 "--no-feature-limit", "--no-tile-size-limit", "--no-tile-compression", "--no-tile-stats",
                 "--clip-bounding-box", f"{west},{south},{east},{north}"],
                stdin=subprocess.PIPE, text=True,
            )  # fmt: skip
            passes.append((tiles, process, step))
        count = 0
        between = False  # a line that is not a multiple of INTERVAL: what makes a file version 2
        for ele, feature in lines(grid, folder, stretch, interval):
            for _, process, step in passes:
                if ele % step == 0:
                    process.stdin.write(feature)
            between = between or ele % INTERVAL != 0
            count += 1
        found = {}  # one file per tile; a later pass replaces an earlier one
        for tiles, process, _ in passes:
            process.stdin.close()
            if process.wait() != 0:
                raise SystemExit("tippecanoe failed")
            for z in os.listdir(tiles):
                if z.isdigit():
                    for x in os.listdir(os.path.join(tiles, z)):
                        for name in os.listdir(os.path.join(tiles, z, x)):
                            y = int(name.split(".")[0])
                            found[zxy_to_tileid(int(z), int(x), y)] = os.path.join(tiles, z, x, name)
        with open(os.path.join(tiles, "metadata.json"), encoding="utf-8") as f:
            layers = json.loads(json.load(f)["json"])["vector_layers"]
        layers[0]["minzoom"] = MIN_ZOOM
        with open(out, "wb") as f:
            writer = Writer(f)
            for tile_id, path in sorted(found.items()):
                with open(path, "rb") as tile:
                    # mtime 0: the same lines give the same bytes on another day.
                    writer.write_tile(tile_id, gzip.compress(tile.read(), 9, mtime=0))
            writer.finalize(
                {
                    "tile_type": TileType.MVT,
                    "tile_compression": Compression.GZIP,
                    "min_zoom": MIN_ZOOM,
                    "max_zoom": MAX_ZOOM,
                    "min_lon_e7": int(west * 1e7),
                    "min_lat_e7": int(south * 1e7),
                    "max_lon_e7": int(east * 1e7),
                    "max_lat_e7": int(north * 1e7),
                    "center_zoom": ALL_LINES_ZOOM,
                    "center_lon_e7": int((west + east) / 2 * 1e7),
                    "center_lat_e7": int((south + north) / 2 * 1e7),
                },
                {
                    "name": region["name"],
                    "format": FORMAT,
                    "version": "2" if between else "1",
                    "interval": FINE_INTERVAL if between else INTERVAL,
                    "attribution": elevation.attribution_of(region),
                    "vector_layers": layers,
                },
            )
    size = os.path.getsize(out) / 1e6
    print(f"{region['id']}: {count} contour lines, {len(found)} tiles, zoom {MIN_ZOOM} to {MAX_ZOOM}, {size:.2f} MB")


if __name__ == "__main__":
    build(elevation.region_of(sys.argv[1]), sys.argv[2], sys.argv[3])
