#!/usr/bin/env python3
"""Checks a built relief file or contours file against what their format pages promise.

Requires `pip install pmtiles pillow numpy mapbox-vector-tile` (which brings shapely).

Usage:
  check.py relief FILE LON LAT METRES TOLERANCE
      the altitude read at a place, as the app reads it, is within TOLERANCE of METRES
  check.py contours FILE INTERVAL [LON LAT METRES]
      every tile decodes and every line follows the rules of a file whose finest lines are every
      INTERVAL metres (10: version 1; 5: version 2, those lines at zoom 14 only); with a place,
      the contour that closes around it is the one a summit of METRES must have
"""
import gzip
import io
import math
import sys

import mapbox_vector_tile
import numpy
from PIL import Image
from pmtiles.reader import MmapSource, Reader, all_tiles
from shapely import clip_by_rect
from shapely.geometry import LineString, shape

INTERVAL = 10  # every zoom from ALL_LINES_ZOOM; the finest zoom of a version 2 file adds lines every 5 m
INDEX_EVERY = 50
ALL_LINES_ZOOM = 13


def tile_position(lon, lat, z):
    n = 2**z
    return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n


def altitude(path, lon, lat, zoom=None):
    """Between the centres of the four nearest pixels at the file's finest zoom (relief-file.md)."""
    with open(path, "rb") as f:
        reader = Reader(MmapSource(f))
        z = reader.header()["max_zoom"] if zoom is None else zoom
        x, y = tile_position(lon, lat, z)
        px, py = x * 256 - 0.5, y * 256 - 0.5
        x0, y0 = math.floor(px), math.floor(py)
        fx, fy = px - x0, py - y0

        def pixel(col, row):
            rgb = numpy.array(Image.open(io.BytesIO(reader.get(z, col // 256, row // 256))).convert("RGB"))
            r, g, b = (int(v) for v in rgb[row % 256, col % 256])
            return r * 256 + g + b / 256 - 32768

        a, b, c, d = pixel(x0, y0), pixel(x0 + 1, y0), pixel(x0, y0 + 1), pixel(x0 + 1, y0 + 1)
        return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def relief(path, lon, lat, expected, tolerance):
    found = altitude(path, lon, lat)
    print(f"{path}: {found:.2f} m at {lat}, {lon}; expected {expected} ± {tolerance}")
    if abs(found - expected) > tolerance:
        raise SystemExit("FAILED: altitude out of tolerance")


def contour_tiles(path):
    with open(path, "rb") as f:
        reader = Reader(MmapSource(f))
        header = reader.header()
        metadata = reader.metadata()
        # Kept compressed and decoded one at a time: a whole region decoded at once fills the runner's memory.
        tiles = dict(all_tiles(reader.get_bytes))
    return header, metadata, tiles


def decoded(data):
    return mapbox_vector_tile.decode(gzip.decompress(data))


def enclosing(tiles, lon, lat, zoom, reach_meters=1500):
    """The highest contour that goes round a place.

    A line goes round a place when a straight walk away from it crosses the line an odd number of
    times. Walked in 32 directions, so a walk that only brushes a line does not decide.
    """
    x, y = tile_position(lon, lat, zoom)
    per_meter = 2**zoom / (2 * math.pi * 6378137 * math.cos(math.radians(lat)))
    reach = reach_meters * per_meter
    nearby = []
    for (z, tx, ty), data in tiles.items():
        if z != zoom or abs(tx + 0.5 - x) > reach + 1 or abs(ty + 0.5 - y) > reach + 1:
            continue
        layer = decoded(data).get("contours", {"features": [], "extent": 4096})
        for feature in layer["features"]:
            geometry = shape(feature["geometry"])
            for part in geometry.geoms if geometry.geom_type == "MultiLineString" else [geometry]:
                # Decoded in tile units with y up: to tiles of this zoom with y down.
                points = [(tx + px / layer["extent"], ty + 1 - py / layer["extent"]) for px, py in part.coords]
                # A tile repeats a little of its neighbours: cut, so no crossing is counted twice.
                nearby.append((feature["properties"]["ele"], clip_by_rect(LineString(points), tx, ty, tx + 1, ty + 1)))
    votes = {}
    for k in range(32):
        angle = 2 * math.pi * (k + 0.5) / 32
        walk = LineString([(x, y), (x + reach * math.cos(angle), y + reach * math.sin(angle))])
        crossings = {}
        for ele, line in nearby:
            hit = walk.intersection(line)
            if not hit.is_empty:
                crossings[ele] = crossings.get(ele, 0) + len(getattr(hit, "geoms", [hit]))
        for ele, count in crossings.items():
            votes[ele] = votes.get(ele, 0) + count % 2
    around = [ele for ele, odd in votes.items() if odd > 16]
    return max(around) if around else None


def contours(path, interval, place=None):
    header, metadata, tiles = contour_tiles(path)
    version = {10: "1", 5: "2"}[interval]
    assert metadata.get("format") == "ostie-contours", metadata
    assert (metadata.get("version"), metadata.get("interval")) == (version, interval), metadata
    assert metadata.get("attribution"), "no attribution"
    assert (header["min_zoom"], header["max_zoom"]) == (11, 14), header
    assert [layer["id"] for layer in metadata["vector_layers"]] == ["contours"], metadata["vector_layers"]
    count = 0
    elevations = set()
    zooms_between = set()  # the zooms that hold a line between two multiples of INTERVAL
    for (z, x, y), data in tiles.items():
        tile = decoded(data)
        assert set(tile) <= {"contours"}, f"unexpected layers in {z}/{x}/{y}: {set(tile)}"
        for feature in tile.get("contours", {"features": []})["features"]:
            properties = feature["properties"]
            ele, index = properties["ele"], properties["index"]
            assert set(properties) == {"ele", "index"}, properties
            assert isinstance(ele, int) and ele % interval == 0, f"ele {ele!r} in {z}/{x}/{y}"
            assert ele >= -500, f"ele {ele} in {z}/{x}/{y}: the blur of a hole in the grid"
            if ele % INTERVAL:
                zooms_between.add(z)
            assert index is (ele % INDEX_EVERY == 0), f"index {index!r} for ele {ele} in {z}/{x}/{y}"
            assert index or z >= ALL_LINES_ZOOM, f"a line that is not an index line at zoom {z}"
            assert feature["geometry"]["type"] in ("LineString", "MultiLineString"), feature["geometry"]["type"]
            count += 1
            elevations.add(ele)
    assert count > 0, "no contour at all"
    expected = {header["max_zoom"]} if interval < INTERVAL else set()
    assert zooms_between == expected, f"lines every {interval} m at zooms {sorted(zooms_between)}, not {sorted(expected)}"
    largest = max(len(data) for data in tiles.values())
    print(
        f"{path}: {len(tiles)} tiles, {count} lines in tiles, ele {min(elevations)} to {max(elevations)} m, "
        f"all multiples of {interval}, version {version}, index every {INDEX_EVERY}; largest tile {largest / 1000:.0f} kB"
    )
    if place:
        lon, lat, summit = place
        found = enclosing(tiles, lon, lat, header["max_zoom"])
        # A summit of 560 m is inside the 550 m line, and inside the 560 m line too if it is just over.
        allowed = {math.floor(summit / interval) * interval, math.ceil(summit / interval) * interval - interval}
        print(f"highest contour round {lat}, {lon}: {found} m; a summit of {summit:g} m allows {sorted(allowed)}")
        if found not in allowed:
            raise SystemExit("FAILED: the highest closed contour is not the right one")


if __name__ == "__main__":
    kind, path, *numbers = sys.argv[1:]
    numbers = [float(v) for v in numbers]
    if kind == "relief":
        relief(path, *numbers)
    else:
        contours(path, int(numbers[0]), numbers[1:] or None)
