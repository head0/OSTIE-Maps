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

Try it on a 10 km square, without touching `regions.json` (`fixtures.json` holds the test areas):

```bash
sudo apt-get install gdal-bin tippecanoe
pip install pmtiles pillow numpy mapbox-vector-tile
export REGIONS=fixtures.json
python3 elevation.py kneiff-copernicus out/kneiff.grid.tif
python3 relief.py kneiff-copernicus out/kneiff.relief.pmtiles out/kneiff.grid.tif
python3 contours.py kneiff-copernicus out/kneiff.grid.tif out/kneiff.contours.pmtiles
python3 check.py relief out/kneiff.relief.pmtiles 6.03709 50.15773 560 10   # Kneiff, 560 m, within 10 m
python3 check.py contours out/kneiff.contours.pmtiles 6.03709 50.15773 560  # rules of the format, and the line round the summit
```

The *Elevation and contours* workflow does exactly this on every pull request.

## Build locally

Requires [`pmtiles`](https://github.com/protomaps/go-pmtiles/releases), `jq`, `curl`, and Python 3 with `pip install osmium pmtiles pillow numpy`; for a region with an `elevation` key also GDAL and tippecanoe (`apt-get install gdal-bin tippecanoe`):

```bash
./build.sh out https://example.org/maps        # latest Protomaps build
./build.sh out https://example.org/maps 20261101
```

## Licences

- **Map data:** © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/). Tiles produced with [Protomaps](https://protomaps.com); names read from the [Geofabrik](https://download.geofabrik.de) extracts. Anyone showing these maps must credit OpenStreetMap; the OSTIE app does so on the map.
- **Elevation:** [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) on AWS Open Data (SRTM, EU-DEM and others); credits in their [attribution list](https://github.com/tilezen/joerd/blob/master/docs/attribution.md). For a region with an `elevation` key, the credit is written in its relief and contours files:
  - Luxembourg: LiDAR terrain model, Administration du cadastre et de la topographie, [CC0](https://creativecommons.org/publicdomain/zero/1.0/);
  - France: RGE ALTI®, IGN, [Licence Ouverte Etalab 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/);
  - elsewhere: Copernicus DEM GLO-30, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA; all rights reserved.
- **Scripts and workflow:** GPL-3.0, like OSTIE. See [LICENSE](LICENSE).
