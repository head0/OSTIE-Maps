#!/usr/bin/env python3
"""Prints the outline of a French region as a "polygon" for regions.json, from IGN's ADMIN EXPRESS.

The region's official geometry (ADMIN EXPRESS COG CARTO, read from the Géoplateforme's WFS
service) is reduced to its largest piece, simplified (Douglas-Peucker) and rounded to 4 decimals,
so that the outline stays a few hundred points: names.py tests every name against it.
Islands apart from the main piece are left out (none in Grand Est; Brittany, Provence and the
Atlantic coast have some).

Usage: outline.py INSEE_REGION_CODE [TOLERANCE_DEGREES]   e.g. outline.py 44 (Grand Est)
Data: © IGN, ADMIN EXPRESS, Licence Ouverte 2.0.
"""
import json
import math
import sys
import urllib.parse
import urllib.request

WFS = "https://data.geopf.fr/wfs/ows"
LAYER = "ADMINEXPRESS-COG-CARTO.LATEST:region"
# 0.01° is about 1 km: the outline only decides which names go into the region's search file.
TOLERANCE = 0.01


def distance(p, a, b):
    """Distance from p to the segment a-b, in degrees (flat: the error is far below the tolerance)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    if dx == 0 and dy == 0:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def simplified(points, tolerance):
    """Douglas-Peucker: the points that keep the line within `tolerance` of the original."""
    keep = {0, len(points) - 1}
    todo = [(0, len(points) - 1)]
    while todo:
        first, last = todo.pop()
        far, at = 0, None
        for i in range(first + 1, last):
            d = distance(points[i], points[first], points[last])
            if d > far:
                far, at = d, i
        if at is not None and far > tolerance:
            keep.add(at)
            todo += [(first, at), (at, last)]
    return [points[i] for i in sorted(keep)]


def ring(geometry, tolerance=TOLERANCE):
    """The outer ring of the largest piece (most points) of a Polygon or MultiPolygon, closed."""
    polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    outer = max((p[0] for p in polygons), key=len)
    return [[round(x, 4), round(y, 4)] for x, y in simplified(outer, tolerance)]


def fetch(code):
    query = urllib.parse.urlencode({
        "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": LAYER,
        "OUTPUTFORMAT": "application/json", "SRSNAME": "EPSG:4326", "CQL_FILTER": f"code_insee='{code}'",
    })  # fmt: skip
    with urllib.request.urlopen(f"{WFS}?{query}", timeout=120) as response:
        features = json.load(response)["features"]
    if len(features) != 1:
        raise SystemExit(f"Expected one region with INSEE code {code}, found {len(features)}")
    return features[0]


if __name__ == "__main__":
    feature = fetch(sys.argv[1])
    points = ring(feature["geometry"], float(sys.argv[2]) if len(sys.argv) > 2 else TOLERANCE)
    print(f"{feature['properties']['nom_officiel']}: {len(points)} points", file=sys.stderr)
    print(json.dumps(points, separators=(", ", ": ")))
