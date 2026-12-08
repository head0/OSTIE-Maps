# OSTIE maps

Ready-made offline maps for [OSTIE](https://github.com/head0/OSTIE), the open source tactical map app. The app offers them at first launch and downloads the one you choose; once on the phone, a map never expires and needs no network.

## What is published

Every month (and on demand), the *Publish maps* workflow builds:

- one **region map** per entry of [`regions.json`](regions.json), with full detail (zoom 15);
- one **names file** per region (`<id>.names`): its places, streets and house numbers, for the app's offline search ("marseille", "31 route de Peppange à Bettembourg"). Format: `docs/formats/names-file.md` in the OSTIE repository;
- one **relief file** per region (`<id>.relief.pmtiles`): its elevation, about 25 m per pixel, for the hillshade, the altitude, the elevation profile and the line of sight. Format: `docs/formats/relief-file.md` in the OSTIE repository;
- one **contours file** (`<id>.contours.pmtiles`) for each region that names its elevation source (see [Relief and contours](#relief-and-contours)): contour lines every 10 m as vector tiles. Format: `docs/formats/contours-file.md` in the OSTIE repository;
- a **light world map** (zoom 5, about 15 MB);
- **`catalogue.json`**, the list the app reads: name, file, download address, size, SHA-256 checksum, bounding box. Format: `docs/formats/map-catalogue.md` in the OSTIE repository.

They are attached to a GitHub release. The latest catalogue is always at:

```
https://github.com/head0/ostie-maps/releases/latest/download/catalogue.json
```

Only the two most recent releases are kept.

## Regions

| Id | Area |
| --- | --- |
| `luxembourg` | Luxembourg and its immediate surroundings |
| `metz-luxembourg` | A band from Metz to Luxembourg City |
| `provence` | Gap, Arles, Marseille, Toulon |
| `normandie` | Normandy, Cotentin included |

A region can name the source of its base map with `"base"`: `"osm"` (the default: OpenStreetMap, cut from the Protomaps daily build) or `"bdtopo"` (IGN BD TOPO, France only; give the département as IGN names it, for example `"bdtopo": "D057"`). Whatever the source, the file has the same layers, so the app draws it with the same style. None of the published regions uses `bdtopo` yet.

To add a region, add an entry to `regions.json`: an `id` (lowercase, dashes), a `name`, a `maxzoom` (15 = full detail) and a `polygon` of `[longitude, latitude]` points, closed (last point = first point), and `osm`, the [Geofabrik](https://download.geofabrik.de) extracts that cover it (their path without `-latest.osm.pbf`; names outside these extracts are not searchable). An optional `relief_maxzoom` sets the finest zoom of the relief file (12 by default, about 25 m per pixel; each step more is four times the size). Then run *Actions* → *Publish maps* → *Run workflow*.

## Relief and contours

Without an `elevation` key a region is built as before: its relief file comes from the [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) on AWS and it has no contours file.

With `"elevation": "<source>"` the region's elevation goes through one grid (`elevation.py`, GDAL): a GeoTIFF of altitudes in Web Mercator, 5 m per pixel at the finest. The relief file (`relief.py`, same format and zooms as before) and the contours file (`contours.py`, GDAL and tippecanoe) are both made from it, and the catalogue entry gets a `contours` key.

| `elevation` | Source | Where it is read | Grid |
| --- | --- | --- | --- |
| `lidar-lu` | Luxembourg LiDAR 2024 terrain model, 50 cm, CC0, [data.public.lu](https://data.public.lu/fr/datasets/lidar-2024-releve-3d-du-territoire-luxembourgeois/) | one cloud-optimised GeoTIFF of 40 GB on `download.data.public.lu`; GDAL reads only the part and the overview it needs | 5 m |
| `rgealti` | IGN RGE ALTI, 1 to 5 m, Licence Ouverte Etalab 2.0, [Géoplateforme](https://cartes.gouv.fr/rechercher-une-donnee/dataset/IGNF_RGE-ALTI) | raw altitudes from the image service `data.geopf.fr/wms-r` (layer `ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES`), in blocks of 20 km | 5 m |
| `copernicus` | Copernicus DEM GLO-30, 30 m, free with attribution, [AWS Open Data](https://registry.opendata.aws/copernicus-dem/) | one-degree tiles on `copernicus-dem-30m.s3.amazonaws.com` | 15 m |

Where `lidar-lu` or `rgealti` has no data (across the border), the grid keeps Copernicus. Copernicus follows the top of forests and buildings, not the ground: its contours show the edges of woods. `ELEVATION_SOURCE=/path/to/file.tif` makes `elevation.py` read a local copy of a source instead of its address.

Contours: one layer `contours`, attributes `ele` (metres, multiples of 10) and `index` (true every 50 m), zooms 11 to 14, only the index lines below zoom 13.

Try it on a 10 km square, without touching `regions.json` (`fixtures-elevation.json` holds the test areas):

```bash
sudo apt-get install gdal-bin tippecanoe
pip install pmtiles pillow numpy mapbox-vector-tile
export REGIONS=fixtures-elevation.json
python3 elevation.py kneiff-copernicus out/kneiff.grid.tif
python3 relief.py kneiff-copernicus out/kneiff.relief.pmtiles out/kneiff.grid.tif
python3 contours.py kneiff-copernicus out/kneiff.grid.tif out/kneiff.contours.pmtiles
python3 check.py relief out/kneiff.relief.pmtiles 6.03709 50.15773 560 10   # Kneiff, 560 m, within 10 m
python3 check.py contours out/kneiff.contours.pmtiles 6.03709 50.15773 560  # rules of the format, and the line round the summit
```

The *Elevation and contours* workflow does this on every pull request for one 10 km square per source (only the Copernicus one blocks: the other two read national servers). Its *luxembourg* job, on demand, builds the whole Luxembourg region from the LiDAR: about 6 minutes on a GitHub runner, 17 MB of contours and 14 MB of relief (08/12/2026). `luxembourg` is the first region with an `elevation` key.

## Build locally

Requires [`pmtiles`](https://github.com/protomaps/go-pmtiles/releases), `jq`, `curl`, and Python 3 with `pip install osmium pmtiles pillow numpy`; for a region with an `elevation` key also GDAL and tippecanoe (`apt-get install gdal-bin tippecanoe`):

```bash
./build.sh out https://example.org/maps        # latest Protomaps build
./build.sh out https://example.org/maps 20261101
```

A region built from BD TOPO also needs `7z`, Java 25 or later and, for the download, about 3 GB of free disk per département; see [`sources/bdtopo.sh`](sources/bdtopo.sh).

## One schema for every source

The app has one map style. It reads a fixed list of tile layers and attribute values, written in [`schema.json`](schema.json) (described in `docs/formats/map-tiles.md` in the OSTIE repository): the Protomaps basemap layers, restricted to what the style uses. OpenStreetMap maps already have that shape. Any other source is converted into it:

| Source | `base` | Tool | Mapping |
| --- | --- | --- | --- |
| OpenStreetMap | `osm` | `pmtiles extract` from the Protomaps build | none needed |
| IGN BD TOPO (France) | `bdtopo` | [Planetiler](https://github.com/onthegomap/planetiler) 0.11.2 | [`sources/bdtopo.yml`](sources/bdtopo.yml), summary in [`sources/bdtopo.md`](sources/bdtopo.md) |

To add a source:

1. Write `sources/<name>.yml`, a Planetiler mapping file that gives each class of the source the layer and the `kind` of `schema.json` (start from `bdtopo.yml`), and `sources/<name>.sh`, which fetches the data and runs Planetiler (same arguments as `bdtopo.sh`; it prints the credit line of the data).
2. Add the name to the `case` of `build.sh`, and a region using it to [`fixtures.json`](fixtures.json).
3. Run the checks below. `check_schema.py` must find features for every layer of the style, or the layer must be listed as empty for a stated reason.

## Check a map

```bash
pip install pmtiles mapbox-vector-tile
python3 check_schema.py out/luxembourg.pmtiles      # what each layer of the style would draw
python3 check_schema.py --check-schema schema.json  # schema.json still matches the style
```

`check_schema.py` decodes every tile and applies the style's own filters; it fails if a layer of the style finds nothing. The *Check the pipeline* workflow runs it on every pull request, on the small area of `fixtures.json` (Schengen) built from each source, and attaches pictures of both maps.

## See a map (viewer)

[`viewer/`](viewer) is a page that shows a map file with the app's own style and fonts, as the phone does. It works offline.

```bash
(cd viewer && npm ci)          # once: fetches MapLibre GL JS and the PMTiles library
python3 viewer/serve.py out    # prints the address to open, one per map of the folder
```

Choose the map, and optionally the world map, the relief file (hillshade) and the contours file, in the form or in the address: `?map=luxembourg.pmtiles&relief=luxembourg.relief.pmtiles&contours=luxembourg.contours.pmtiles`. The viewer gives the contours file to the style as the source `contours` and draws it with the app's `contours-layers.json`, just above the hillshade.

The style and fonts in `viewer/style` are a copy of the app's: after a change of style in the OSTIE repository, run `viewer/sync-style.sh PATH_TO_OSTIE`, then `python3 check_schema.py --print-schema > schema.json`.

`node viewer/screenshot.js out pictures luxembourg.pmtiles --view 12/49.61/6.13` saves pictures with a headless browser (needs Playwright) and fails if the map is blank or the page reports an error.

## Licences

- **Map data:** © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/). Tiles produced with [Protomaps](https://protomaps.com); names read from the [Geofabrik](https://download.geofabrik.de) extracts. Anyone showing these maps must credit OpenStreetMap; the OSTIE app does so on the map.
- **Map data of regions built from BD TOPO:** © [IGN](https://geoservices.ign.fr/bdtopo), BD TOPO®, under the [Licence Ouverte / Open Licence 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/). The catalogue carries the credit line and the date of the data for each such region.
- **Elevation:** [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) on AWS Open Data (SRTM, EU-DEM and others); credits in their [attribution list](https://github.com/tilezen/joerd/blob/master/docs/attribution.md). For a region with an `elevation` key, the credit is written in its relief and contours files:
  - Luxembourg: LiDAR terrain model, Administration du cadastre et de la topographie, [CC0](https://creativecommons.org/publicdomain/zero/1.0/);
  - France: RGE ALTI®, IGN, [Licence Ouverte Etalab 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/);
  - elsewhere: Copernicus DEM GLO-30, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA; all rights reserved.
- **Scripts and workflow:** GPL-3.0, like OSTIE. See [LICENSE](LICENSE).
