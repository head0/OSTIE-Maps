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
import subprocess
import sys
import tempfile

from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer

import elevation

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
    with open(vrt, "w", encoding="utf-8") as f:
        f.write(text)
    return vrt


def lines(grid, folder, stretch, interval):
    """Contour lines as GeoJSON features, one by one, with the attributes of the format."""
    info = json.loads(elevation.run("gdalinfo", "-json", grid))
    pixel_meters = info["geoTransform"][1] / stretch
    raw = os.path.join(folder, "contours.fgb")
    elevation.run("gdal_contour", "-q", "-i", interval, "-a", "ele", "-f", "FlatGeobuf",
                  blurred(grid, folder, pixel_meters), raw)  # fmt: skip
    # The grid is in Mercator metres, `stretch` times longer than metres on the ground.
    ogr = subprocess.Popen(
        ["ogr2ogr", "-f", "GeoJSONSeq", "/vsistdout/", raw, "-t_srs", "EPSG:4326",
         "-simplify", str(SIMPLIFY_METERS * stretch), "-lco", "COORDINATE_PRECISION=6",
         "-dialect", "SQLite", "-sql",
         f"SELECT ele, geometry FROM contour WHERE ele >= {LOWEST_METERS} AND ST_Length(geometry) >= {MIN_LENGTH_METERS * stretch}"],
        stdout=subprocess.PIPE, text=True,
    )  # fmt: skip
    for line in ogr.stdout:
        feature = json.loads(line.lstrip("\x1e"))
        ele = round(feature["properties"]["ele"])
        feature["properties"] = {"ele": ele, "index": ele % INDEX_EVERY == 0}
        yield ele, json.dumps(feature, separators=(",", ":")) + "\n"
    if ogr.wait() != 0:
        raise SystemExit("ogr2ogr failed")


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
