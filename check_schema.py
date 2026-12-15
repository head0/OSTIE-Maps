#!/usr/bin/env python3
"""Checks that a map file holds what the app's style draws, whatever source it was built from.

The app has one style (`style.json`) for every map. Each of its layers reads one tile layer and
filters on a few attributes (`kind`, `kind_detail`, `name`...). This script decodes every tile of
a map file, applies the style's own filters and counts the features each style layer would draw.
A style layer that finds nothing is an error, unless it is listed in --may-be-empty (the sea in
Luxembourg, country names in a source that has no countries). The style's `*-tunnel-casing` layers
(the optional is_tunnel) may always be empty.

It also writes and checks `schema.json`, the list of tile layers and attribute values the style
reads: the contract a new source's mapping file has to meet.

Usage:
  check_schema.py MAP.pmtiles [--style viewer/style/style.json] [--may-be-empty id,id] [--json out.json]
  check_schema.py --print-schema [--style ...]     # what the style reads, as JSON
  check_schema.py --check-schema schema.json       # fails if the style reads something else

Requires `pip install pmtiles mapbox-vector-tile`.
"""
import argparse
import collections
import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
POLYGON, LINE, POINT = "Polygon", "LineString", "Point"
OPTIONAL_SUFFIX = "-tunnel-casing"


def evaluate(expr, props, geometry):
    """The value of a style expression for one feature. Only the operators the style uses."""
    if not isinstance(expr, list):
        return expr
    op, args = expr[0], expr[1:]
    if op == "literal":
        return args[0]
    if op == "get":
        return props.get(args[0])
    if op == "has":
        return args[0] in props
    if op == "geometry-type":
        return geometry
    if op == "all":
        return all(evaluate(a, props, geometry) for a in args)
    if op == "any":
        return any(evaluate(a, props, geometry) for a in args)
    if op == "!":
        return not evaluate(args[0], props, geometry)
    if op == "==":
        return evaluate(args[0], props, geometry) == evaluate(args[1], props, geometry)
    if op == "!=":
        return evaluate(args[0], props, geometry) != evaluate(args[1], props, geometry)
    if op == "in":
        return evaluate(args[0], props, geometry) in evaluate(args[1], props, geometry)
    raise ValueError(f"check_schema.py does not know the style operator {op!r}: teach it in evaluate()")


def reads(expr, found):
    """Collects what an expression reads: attribute -> the values it is compared with."""
    if not isinstance(expr, list) or not expr:
        return
    op = expr[0]
    if op in ("get", "has") and isinstance(expr[1], str):
        found[expr[1]]
    elif op in ("==", "!=", "in") and isinstance(expr[1], list) and expr[1][:1] == ["get"]:
        value = expr[2][1] if isinstance(expr[2], list) and expr[2][:1] == ["literal"] else expr[2]
        found[expr[1][1]].update(value if isinstance(value, list) else [value])
    elif op in ("==", "!=", "in") and expr[1] == ["geometry-type"]:
        value = expr[2][1] if isinstance(expr[2], list) else [expr[2]]
        found["$geometry"].update(g.replace("Multi", "") for g in value)
    else:
        for part in expr[1:]:
            reads(part, found)


def style_layers(style):
    """One entry per style layer that reads tiles: its tile layer, zooms, filter and what it reads."""
    layers = []
    for layer in style["layers"]:
        if "source-layer" not in layer:
            continue
        found = collections.defaultdict(set)
        reads(layer.get("filter"), found)
        for group in ("layout", "paint"):
            for value in layer.get(group, {}).values():
                reads(value, found)
        geometry = sorted(found.pop("$geometry", []))
        layers.append({
            "id": layer["id"],
            "layer": layer["source-layer"],
            "geometry": geometry,
            "minzoom": layer.get("minzoom", 0),
            "maxzoom": layer.get("maxzoom", 24),
            "reads": {key: sorted(values) for key, values in sorted(found.items())},
            "filter": layer.get("filter"),
        })
    return layers


def schema_of(style):
    """The schema: per tile layer, the geometry and the attributes (with the values) the style reads."""
    layers = {}
    drawn_by = []
    for entry in style_layers(style):
        tile_layer = layers.setdefault(entry["layer"], {"geometry": set(), "attributes": {}})
        tile_layer["geometry"].update(entry["geometry"] or ["any"])
        for key, values in entry["reads"].items():
            tile_layer["attributes"].setdefault(key, set()).update(values)
        drawn_by.append({k: entry[k] for k in ("id", "layer", "geometry", "minzoom", "maxzoom", "reads")})
    return {
        "format": "ostie-map-tiles",
        "version": "1",
        "based_on": "Protomaps basemap schema, version 4, restricted to what style.json reads",
        "maxzoom": 15,
        "layers": {
            name: {
                "geometry": sorted(content["geometry"]),
                "attributes": {key: sorted(values) for key, values in sorted(content["attributes"].items())},
            }
            for name, content in sorted(layers.items())
        },
        "style_layers": drawn_by,
    }


def check_night(style_path):
    """The night colours (night.json, next to the style) cover every colour the style and the contours draw."""
    folder = os.path.dirname(style_path)
    with open(os.path.join(folder, "night.json"), encoding="utf-8") as handle:
        night = json.load(handle)
    layers = []
    for name in ("style.json", "contours-layers.json"):
        with open(os.path.join(folder, name), encoding="utf-8") as handle:
            layers += json.load(handle)["layers"]
    missing = [f"{layer['id']} {key}" for layer in layers
               for key in layer.get("paint", {})
               if key.endswith("-color") and key not in night.get(layer["id"], {})]
    unknown = [key for key in night if not key.startswith("_") and key not in {layer["id"] for layer in layers}]
    if missing or unknown:
        print(f"night.json lacks {missing} and names layers the style does not have: {unknown}", file=sys.stderr)
        return 1
    print("night.json covers every colour of the style")
    return 0


def count(map_path, style):
    """Counts, over every tile of the file, the features each style layer would draw."""
    from pmtiles.reader import MmapSource, Reader, all_tiles
    import mapbox_vector_tile

    entries = style_layers(style)
    with open(map_path, "rb") as handle:
        source = MmapSource(handle)
        header = Reader(source).header()
        file_maxzoom = header["max_zoom"]
        drawn = {e["id"]: 0 for e in entries}
        zooms = {e["id"]: set() for e in entries}
        per_kind = collections.Counter()
        tiles = 0
        for (z, _x, _y), data in all_tiles(source):
            tiles += 1
            if data[:2] == b"\x1f\x8b":
                data = gzip.decompress(data)
            tile = mapbox_vector_tile.decode(data)
            for name, content in tile.items():
                for feature in content["features"]:
                    geometry = feature["geometry"]["type"].replace("Multi", "")
                    props = feature["properties"]
                    per_kind[(name, geometry, props.get("kind"))] += 1
                    for e in entries:
                        # A layer with minzoom 16 would still draw from the last tiles (over-zoom).
                        if e["layer"] != name or z < min(e["minzoom"], file_maxzoom) or z >= e["maxzoom"]:
                            continue
                        if e["filter"] is None or evaluate(e["filter"], props, geometry):
                            drawn[e["id"]] += 1
                            zooms[e["id"]].add(z)
    return {
        "file": os.path.basename(map_path),
        "bytes": os.path.getsize(map_path),
        "tiles": tiles,
        "minzoom": header["min_zoom"],
        "maxzoom": file_maxzoom,
        "style_layers": [
            {"id": e["id"], "layer": e["layer"], "features": drawn[e["id"]],
             "zooms": [min(zooms[e["id"]]), max(zooms[e["id"]])] if zooms[e["id"]] else None}
            for e in entries
        ],
        "kinds": [
            {"layer": layer, "geometry": geometry, "kind": kind, "features": n}
            for (layer, geometry, kind), n in sorted(per_kind.items(), key=lambda item: str(item[0]))
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("map", nargs="?", help="the map file (.pmtiles) to check")
    parser.add_argument("--style", default=os.path.join(HERE, "viewer", "style", "style.json"))
    parser.add_argument("--may-be-empty", default="", help="style layers allowed to find nothing, comma-separated")
    parser.add_argument("--json", help="also write the full counts to this file")
    parser.add_argument("--print-schema", action="store_true")
    parser.add_argument("--check-schema", metavar="SCHEMA_JSON")
    args = parser.parse_args()

    with open(args.style, encoding="utf-8") as handle:
        style = json.load(handle)

    if args.print_schema:
        print(json.dumps(schema_of(style), indent=2, ensure_ascii=False))
        return 0
    if args.check_schema:
        with open(args.check_schema, encoding="utf-8") as handle:
            if json.load(handle) != schema_of(style):
                print(f"{args.check_schema} does not match what {args.style} reads.\n"
                      "Run check_schema.py --print-schema, update the schema file and every mapping file.",
                      file=sys.stderr)
                return 1
        print(f"{args.check_schema} matches the style")
        return check_night(args.style)
    if not args.map:
        parser.error("a map file is needed")

    allowed = {name for name in args.may_be_empty.split(",") if name}
    unknown = allowed - {e["id"] for e in style_layers(style)}
    if unknown:
        parser.error(f"--may-be-empty names layers the style does not have: {sorted(unknown)}")
    # The style's tunnel layers draw the optional is_tunnel: a map without tunnels leaves them empty.
    allowed |= {e["id"] for e in style_layers(style) if e["id"].endswith(OPTIONAL_SUFFIX)}
    result = count(args.map, style)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, ensure_ascii=False)

    print(f"{result['file']}: {result['bytes']} bytes, {result['tiles']} tiles, "
          f"zoom {result['minzoom']} to {result['maxzoom']}")
    print(f"{'style layer':<26}{'tile layer':<12}{'features':>9}  zooms")
    missing = []
    for row in result["style_layers"]:
        note = ""
        if row["features"] == 0:
            note = "allowed to be empty" if row["id"] in allowed else "MISSING"
            if row["id"] not in allowed:
                missing.append(row["id"])
        zooms = f"{row['zooms'][0]}-{row['zooms'][1]}" if row["zooms"] else "-"
        print(f"{row['id']:<26}{row['layer']:<12}{row['features']:>9}  {zooms:<6} {note}")
    print("\nFeatures per tile layer, geometry and kind (only the layers the style reads):")
    read = {e["layer"] for e in style_layers(style)}
    for row in result["kinds"]:
        if row["layer"] in read:
            print(f"  {row['layer']:<11}{row['geometry']:<11}{str(row['kind']):<20}{row['features']:>8}")
    if missing:
        print(f"\nFAILED: the style would draw nothing for: {', '.join(missing)}", file=sys.stderr)
        return 1
    print("\nOK: every style layer finds features")
    return 0


if __name__ == "__main__":
    sys.exit(main())
