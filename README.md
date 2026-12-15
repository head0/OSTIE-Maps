# OSTIE maps

Ready-made offline maps for [OSTIE](https://github.com/head0/OSTIE2), *Open Source Terrain & Information Engine*, the offline map app for Android and iPhone. This repository holds the scripts that build the maps and the workflows that publish them; the maps themselves are files attached to its [releases](https://github.com/head0/OSTIE-Maps/releases). The app offers them at first launch and downloads the one you choose; once on the phone, a map never expires and needs no network.

What the maps aim for (D-79 and D-82 of OSTIE): you pick your region in a tree by country; the base map comes from IGN's BD TOPO in France and from OpenStreetMap elsewhere; contour lines every 5 m wherever the elevation data allows it. Today: Luxembourg and the 13 regions of France.

**Using the maps** needs nothing from this page: in the app, *Menu* → *My maps* → *Download*. The [OSTIE guide](https://github.com/head0/OSTIE2/blob/main/docs/guide.md) explains the rest. This page is for whoever builds, checks or publishes the maps.

## What a region is

One region is up to four files, plus its entry in the catalogue:

| File | What it holds | Used by the app for |
| --- | --- | --- |
| `<id>.pmtiles` | The map itself: roads, paths, buildings, woods, water, names, as vector tiles up to zoom 15 ([PMTiles](https://github.com/protomaps/PMTiles)) | Drawing the map |
| `<id>.names` | Its places, streets and house numbers (SQLite) | The offline search |
| `<id>.relief.pmtiles` | Its elevation, about 25 m per pixel | Hillshade, altitude, profile, line of sight, slope, walking time |
| `<id>.contours.pmtiles` | Contour lines, every 10 m, every 5 m in close view where the source allows it | Contour lines (regions with an `elevation` key only) |
| its entry in `catalogue.json` | Name, group, files, download addresses, sizes, SHA-256 checksums, bounding box, attribution | The list of regions, the download and its check |

Their formats are written in the OSTIE repository, `docs/formats/` ([map tiles](https://github.com/head0/OSTIE2/blob/main/docs/formats/map-tiles.md), [names](https://github.com/head0/OSTIE2/blob/main/docs/formats/names-file.md), [relief](https://github.com/head0/OSTIE2/blob/main/docs/formats/relief-file.md), [contours](https://github.com/head0/OSTIE2/blob/main/docs/formats/contours-file.md), [catalogue](https://github.com/head0/OSTIE2/blob/main/docs/formats/map-catalogue.md)).

## How the app finds them

The app reads one address, the catalogue of the **latest release** of this repository:

```
https://github.com/head0/ostie-maps/releases/latest/download/catalogue.json
```

The catalogue lists every region with the address of each of its files, which may sit in an older release. The app downloads the files of the region chosen, checks each against its SHA-256, checks the map, and installs it. When a region's files change in a newer catalogue, the app says *Update available*; nothing is downloaded unless the user asks. A newer catalogue therefore never needs to repeat the files of the regions that did not change, and the older releases that hold them must stay.

## What the maps look like

Captures of the OSTIE app on an Android emulator, with the Thionville – Metz map (BD TOPO, relief and contours). The same place by day, at night and in red night: the night colours are part of the map style, not a dark film over the day map.

| Day | Night | Red night |
| --- | --- | --- |
| <img src="screenshots/map-day.jpg" alt="The map by day: forest, paths, contour lines, villages" width="300"> | <img src="screenshots/map-night.jpg" alt="The same place at night: dark ground, light lines and names" width="300"> | <img src="screenshots/map-red-night.jpg" alt="The same place in red night: reds only" width="300"> |
| Forest, paths and contour lines. | The same place at night: dark ground, light lines and names. | The same place in red night: reds only, for eyes used to the dark. |

| Close view | Zoomed out |
| --- | --- |
| <img src="screenshots/map-close-day.jpg" alt="Close view: paths as black dashes, brown contour lines, hillshade" width="450"> | <img src="screenshots/map-wide-day.jpg" alt="Zoomed-out view of the Thionville to Metz region" width="450"> |
| Close view: paths as dashes, contour lines (a line every 5 m where the elevation source allows it), hillshade. | Zoomed out: the Thionville – Metz region, from Thionville to Metz. |

## What is there, what is coming

<!-- downloads: written by send.py, do not edit by hand -->
**What the phone can download today** (catalogue of 18 regions):

| Region | In the app's tree | To download | Published |
| --- | --- | --- | --- |
| Luxembourg | Benelux | 177 MB | 2026-12-10 |
| Auvergne-Rhône-Alpes | France | 2161 MB | 2026-12-15 |
| Bourgogne-Franche-Comté | France | 965 MB | 2026-12-15 |
| Bretagne | France | 577 MB | 2026-12-15 |
| Centre-Val de Loire | France | 639 MB | 2026-12-15 |
| Corse | France | 219 MB | 2026-12-15 |
| Grand Est | France | 1178 MB | 2026-12-15 |
| Hauts-de-France | France | 635 MB | 2026-12-15 |
| Normandie | France | 551 MB | 2026-12-15 |
| Occitanie | France | 1871 MB | 2026-12-15 |
| Pays de la Loire | France | 689 MB | 2026-12-15 |
| Provence (Gap – Arles – Marseille – Toulon) | France | 244 MB | 2026-12-10 |
| Provence-Alpes-Côte d'Azur | France | 1105 MB | 2026-12-15 |
| Île-de-France | France | 371 MB | 2026-12-15 |
| Nouvelle-Aquitaine Nord | France / Nouvelle-Aquitaine | 923 MB | 2026-12-15 |
| Nouvelle-Aquitaine Sud | France / Nouvelle-Aquitaine | 937 MB | 2026-12-15 |
| Metz – Luxembourg | Test | 86 MB | 2026-12-10 |
| Thionville – Metz (BD TOPO) | Test | 42 MB | 2026-12-10 |
<!-- downloads: end -->

**Coming, in this order** (planned: no dates, nothing is published without the project lead's go):

1. Belgium.
2. The German Länder along the border: North Rhine-Westphalia, Rhineland-Palatinate, Saarland, Baden-Württemberg.
3. Then the Netherlands, Switzerland, Spain, the rest of Germany and Italy, in whatever order is practical.

Luxembourg stays the first region tried at each change of the build method.

**Where each country's data comes from** (base map, then elevation and contour interval; the study is ADR 0007 in the OSTIE repository):

- **France:** IGN BD TOPO, with the sea from OpenStreetMap's water polygons (BD TOPO has no sea); IGN RGE ALTI; contours every 5 m. Roads, paths and rails that BD TOPO places below ground (`position_par_rapport_au_sol` -1 to -4: tunnels, underpasses, covered cuttings) carry `is_tunnel: true` in the `roads` layer, as in the OpenStreetMap maps; the other lines carry no such key.
- **Luxembourg:** OpenStreetMap; national LiDAR; every 5 m.
- **Belgium:** OpenStreetMap; Wallonia MNT 2021-2022 (CC BY 4.0), Flanders and Brussels DHMV II (credit Flanders); every 5 m.
- **Germany:** OpenStreetMap; the DGM1 of each Land (1 m, three open licences); every 5 m.
- **Netherlands:** OpenStreetMap; AHN (CC0, nothing asked); every 5 m, few lines on flat land.
- **Switzerland:** OpenStreetMap; swissALTI3D (credit swisstopo); every 5 m.
- **Spain:** OpenStreetMap; MDT02 of IGN-CNIG (CC BY 4.0); every 5 m.
- **Italy:** OpenStreetMap; regional LiDAR where a region has it, TINITALY (10 m, CC BY 4.0) elsewhere; every 5 m or every 10 m.
- Wherever OpenStreetMap is the base map the credit is "© OpenStreetMap contributors, ODbL".

**What a region weighs.** One whole French region, Grand Est, measured: map 696 MB, relief 177 MB, contours 410 MB, names 29 MB, about 1.3 GB in all. That is the order of size for a large region; smaller regions weigh much less.

## What is published

Run by hand, the *Publish maps* workflow builds:

- one **region map** per entry of [`regions.json`](regions.json), with full detail (zoom 15);
- one **names file** per region (`<id>.names`): its places, streets and house numbers, for the app's offline search ("marseille", "31 route de Peppange à Bettembourg"). Format: `docs/formats/names-file.md` in the [OSTIE repository](https://github.com/head0/OSTIE2);
- one **relief file** per region (`<id>.relief.pmtiles`): its elevation, about 25 m per pixel, for the hillshade, the altitude, the elevation profile and the line of sight. Format: `docs/formats/relief-file.md` in the [OSTIE repository](https://github.com/head0/OSTIE2);
- one **contours file** (`<id>.contours.pmtiles`) for each region that names its elevation source (see [Relief and contours](#relief-and-contours)): contour lines every 10 m (every 5 m in close view where the source allows it) as vector tiles. Format: `docs/formats/contours-file.md` in the [OSTIE repository](https://github.com/head0/OSTIE2);
- a **light world map** (zoom 5, about 15 MB);
- **`catalogue.json`**, the list the app reads: name, file, download address, size, SHA-256 checksum, bounding box. Format: `docs/formats/map-catalogue.md` in the [OSTIE repository](https://github.com/head0/OSTIE2).

They are attached to a GitHub release. *Publish maps* keeps only the two most recently published releases, and refuses to run while the latest release comes from `send.py` (its cleanup would delete releases whose files the catalogue still points to).

## Publish regions built on the workshop PC (`send.py`)

The large regions are built on the workshop PC (next section) and sent with `send.py`, run from Windows in this repository with `gh` signed in there (never from WSL). Since D-87 of OSTIE a region whose build ended and whose checks passed is sent without asking; anything else that changes what phones download (removing a region, a new catalogue format, another country's first region) waits for the project lead's word.

```bash
python send.py grand-est provence-alpes-cote-d-azur            # dry run: what it would upload and publish
python send.py --upload grand-est provence-alpes-cote-d-azur   # does it
python send.py --groups                                       # dry run: published regions moved to the groups below
python send.py --groups --upload                              # does it: a new release with the catalogue alone
python send.py --table                                        # only rewrites the table above
```

- **Without `--upload` it is a dry run:** it prints what it would upload and publish, and creates, changes or sends nothing. Run it first.
- It reads `H:\OSTIE-data\out\<id>` (or `--data`), and refuses a region with a failed or missing check, a missing or changed file, or a file over 2 GB (GitHub's limit for a release file).
- It makes a new release with these files and a catalogue that is the published one plus them (or with them in place of the same ids). The release stays a draft until every file is in it, the catalogue last: the app sees all of it or nothing.
- **Nothing is ever overwritten or deleted.** The other regions keep their addresses in the releases that already hold them, so those releases must stay.
- After an upload it rewrites the downloads table at the top of this page, between the two `downloads` markers; that table is never edited by hand. The change stays local: commit it on a branch and open a pull request.

## Build a region on the workshop PC

A whole French region takes hours and tens of GB of work space: more than a GitHub runner has. They are built on the workshop PC, in WSL (Ubuntu), with the same `build.sh` as the workflows. How the PC is set up, where the data lives and how to undo it all: [`docs/WORKSHOP.md`](https://github.com/head0/OSTIE2/blob/main/docs/WORKSHOP.md) in the OSTIE repository.

```bash
FILE=regions-trial.json ./build-region.sh grand-est      # one region
./build-queue.sh bretagne corse normandie                 # several, one after the other (regions-trial.json by default)
```

- **`build-region.sh REGION_ID`** builds one region whole and publishes nothing. It works in `~/ostie/work-<id>` (`OSTIE_HOME`), keeps the downloads in `/mnt/h/OSTIE-data/downloads` (`OSTIE_DATA`; IGN's files are kept while 300 GB stay free there), and writes the results to `OSTIE_DATA/out/<id>/`: the files of the region, its `catalogue.json`, `BUILD` and `TOOLS`, the time and memory of each step (`figures-<id>.txt`) and the checks (`checks-<id>.txt`).
- **The checks:** `pmtiles verify` on every file, `check.py contours` on the contours, and `check_schema.py` on the map (reported, not blocking: a small region can lack a kind of place). The script ends with exit code 0, and deletes its work folder, only if the build and the blocking checks passed; otherwise the work folder is kept to look at. `send.py` refuses a region whose checks failed.
- **`build-queue.sh REGION_ID...`** runs `build-region.sh` for each region in turn, for days if need be. A region that fails is noted and the next one starts; nothing is retried. Before each region it stops if a disk is too full (`D_MIN`, 100 GB, on the disk that holds WSL; `H_MIN`, 20 GB, where the data goes). Each event is a line of `~/ostie/queue-status.txt`.

## Regions

Two files list the regions:

- [`regions.json`](regions.json), which *Publish maps* builds: `luxembourg` (`benelux`), `provence` and `normandie` (`france`, OpenStreetMap base maps), and the trial maps `metz-luxembourg` and `thionville-metz` (`test`; Thionville – Metz is drawn from BD TOPO).
- [`regions-trial.json`](regions-trial.json), which only *Build one region* and the workshop PC read: the 13 French regions drawn from BD TOPO, each with its region code and RGE ALTI (Nouvelle-Aquitaine in two halves, cut at 45.1° N). The published French regions come from this file, sent with `send.py`; a region sent from there replaces a published one of the same id (`normandie`).

The app shows the regions as a tree (D-82 of OSTIE): countries or groups first, a press opens the next level. Each region says where it sits with `"group"`, the ids of the groups from the top: `["france"]`, `["benelux"]`, later `["benelux", "belgium"]` for a country cut further. The ids are lowercase with dashes; the app names in French and English the ones it knows (`france`, `benelux`, `belgium`, `netherlands`, `luxembourg`, `germany`, `switzerland`, `italy`, `spain`) and shows any other id as written. The id `test` is for trial maps, kept apart from the real ones. `build.sh` copies the key as is into `catalogue.json`; an older app ignores it and shows its flat list, so the catalogue stays version 1. `test_regions.py` checks that every region of `regions.json` has one.

A region can name the source of its base map with `"base"`: `"osm"` (the default: OpenStreetMap, cut from the Protomaps daily build) or `"bdtopo"` (IGN BD TOPO, France only; give the département as IGN names it, for example `"bdtopo": "D057"`). Whatever the source, the file has the same layers, so the app draws it with the same style. `thionville-metz` is the first region that uses it (with `"elevation": "rgealti"`): the *Build one region* workflow builds any region of `regions.json` whole, on demand, and attaches the files without publishing them (D057 map 33 MB in about 1 min, RGE ALTI grid 2.5 min, contours 3.4 MB, relief 2.8 MB, 09/12/2026). Its rectangle (6.00 to 6.45 E, 49.02 to 49.47 N) is empty where it crosses into Germany and Luxembourg (north-east corner) and, along its west edge, where it reaches Meurthe-et-Moselle.

**A whole French region.** IGN also publishes BD TOPO per administrative region: `"bdtopo": "R44"` takes the GeoPackage of Grand Est (all its départements in one file, 2.0 GB to download), so a region over several départements needs nothing more than its code (`R11` Île-de-France, `R24` Centre-Val de Loire, `R27` Bourgogne-Franche-Comté, `R28` Normandie, `R32` Hauts-de-France, `R44` Grand Est, `R52` Pays de la Loire, `R53` Bretagne, `R75` Nouvelle-Aquitaine, `R76` Occitanie, `R84` Auvergne-Rhône-Alpes, `R93` Provence-Alpes-Côte d'Azur, `R94` Corse). Its `polygon` is the region's own outline: `python3 outline.py 44` prints it from IGN's ADMIN EXPRESS (largest piece only, simplified to about 1 km, a few hundred points; islands apart from it are left out). A region being tried goes in [`regions-trial.json`](regions-trial.json), which only *Build one region* reads (input *file*): *Publish maps* reads `regions.json` alone, so it publishes nothing of the trial file (`send.py` can, one region at a time).

To add a region, add an entry to `regions.json`: an `id` (lowercase, dashes), a `name`, its `group` (above), a `maxzoom` (15 = full detail) and a `polygon` of `[longitude, latitude]` points, closed (last point = first point), and `osm`, the [Geofabrik](https://download.geofabrik.de) extracts that cover it (their path without `-latest.osm.pbf`; names outside these extracts are not searchable). An optional `relief_maxzoom` sets the finest zoom of the relief file (12 by default, about 25 m per pixel; each step more is four times the size). Then run *Actions* → *Publish maps* → *Run workflow*.

Step by step, for someone who is not a programmer (a copy of this repository with its own region, built with *Build one region*, then the map opened on the phone): the OSTIE guide, *Your own maps, step by step* ([English](https://github.com/head0/OSTIE2/blob/main/docs/guide.md#your-own-maps-step-by-step), [français](https://github.com/head0/OSTIE2/blob/main/docs/guide.fr.md#tes-propres-cartes-pas-à-pas)). It also covers QGIS, Mobile Atlas Creator and aerial photos.

## Relief and contours

Without an `elevation` key a region is built as before: its relief file comes from the [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) on AWS and it has no contours file.

With `"elevation": "<source>"` the region's elevation goes through one grid (`elevation.py`, GDAL): a GeoTIFF of altitudes in Web Mercator, 5 m per pixel at the finest. The relief file (`relief.py`, same format and zooms as before) and the contours file (`contours.py`, GDAL and tippecanoe) are both made from it, and the catalogue entry gets a `contours` key.

**Time and memory of a large region.** The RGE ALTI blocks are fetched 3 at a time (`OSTIE_DOWNLOADS`, at most 4: a public server). The contour lines are drawn in strips of at most 5,000 rows and 60 million pixels of the grid (about 1.2 GB each), as many at once as the cores and the free memory allow (`OSTIE_WORKERS`, at most 8; 1.5 GB a strip is assumed), and the lines that cross a strip are put back together at their shared vertex (`strips.py`): the lines are the same as in one pass, which `test_contours.py` checks on a made-up grid with holes. A small region is one strip. The scripts print their steps with the time of day (`[10:41:38 +12.3 min] …`), and *Build one region* adds them to its figures.

| `elevation` | Source | Where it is read | Grid |
| --- | --- | --- | --- |
| `lidar-lu` | Luxembourg LiDAR 2024 terrain model, 50 cm, CC0, [data.public.lu](https://data.public.lu/fr/datasets/lidar-2024-releve-3d-du-territoire-luxembourgeois/) | one cloud-optimised GeoTIFF of 40 GB on `download.data.public.lu`; GDAL reads only the part and the overview it needs | 5 m |
| `rgealti` | IGN RGE ALTI, 1 to 5 m, Licence Ouverte Etalab 2.0, [Géoplateforme](https://cartes.gouv.fr/rechercher-une-donnee/dataset/IGNF_RGE-ALTI) | raw altitudes from the image service `data.geopf.fr/wms-r` (layer `ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES`), in blocks of 20 km | 5 m |
| `copernicus` | Copernicus DEM GLO-30, 30 m, free with attribution, [AWS Open Data](https://registry.opendata.aws/copernicus-dem/) | one-degree tiles on `copernicus-dem-30m.s3.amazonaws.com` | 15 m |

Where `lidar-lu` or `rgealti` has no data (across the border), the grid keeps Copernicus. Copernicus follows the top of forests and buildings, not the ground: its contours show the edges of woods. `ELEVATION_SOURCE=/path/to/file.tif` makes `elevation.py` read a local copy of a source instead of its address.

Contours: one layer `contours`, attributes `ele` (metres) and `index` (true every 50 m), zooms 11 to 14: only the index lines below zoom 13, a line every 10 m from there. With `lidar-lu` or `rgealti`, zoom 14 also has a line every 5 m (`index` false) and the file is version 2 with `interval` 5; otherwise it is version 1 with `interval` 10.

Try it on a 10 km square, without touching `regions.json` (`fixtures-elevation.json` holds the test areas):

```bash
sudo apt-get install gdal-bin tippecanoe
pip install -r requirements.txt
export REGIONS=fixtures-elevation.json
python3 elevation.py kneiff-copernicus out/kneiff.grid.tif
python3 relief.py kneiff-copernicus out/kneiff.relief.pmtiles out/kneiff.grid.tif
python3 contours.py kneiff-copernicus out/kneiff.grid.tif out/kneiff.contours.pmtiles
python3 check.py relief out/kneiff.relief.pmtiles 6.03709 50.15773 560 10   # Kneiff, 560 m, within 10 m
python3 check.py contours out/kneiff.contours.pmtiles 10 6.03709 50.15773 560  # rules of the format, and the line round the summit
```

The *Elevation and contours* workflow does this on every pull request for one 10 km square per source (only the Copernicus one blocks: the other two read national servers). Its *luxembourg* job, on demand, builds the whole Luxembourg region from the LiDAR: about 6 minutes on a GitHub runner, 17 MB of contours and 14 MB of relief (08/12/2026). `luxembourg` is the first region with an `elevation` key.

## Build locally

Requires [`pmtiles`](https://github.com/protomaps/go-pmtiles/releases) (`./install_pmtiles.sh` installs the version the builds use), `jq`, `curl`, and Python 3 with `pip install -r requirements.txt`; for a region with an `elevation` key also GDAL and tippecanoe (`apt-get install gdal-bin tippecanoe`):

```bash
./build.sh out https://example.org/maps        # latest Protomaps build
./build.sh out https://example.org/maps 20261101
```

A region built from BD TOPO also needs `7z`, Java 25 or later and, for the download, about 3 GB of free disk per département; see [`sources/bdtopo.sh`](sources/bdtopo.sh).

## Reproducing a build

The same inputs and the same tools give the same files, byte for byte: every map, names, relief and contours file, and `catalogue.json` (built with the same download address).

```bash
./check_reproducible.sh out            # builds the regions of fixtures.json twice and compares the checksums
```

The *Check the pipeline* workflow runs it on every pull request: the second build is made later, in another folder, from another working directory and in another time zone, and the job fails if one byte differs.

To build a published release again, give `build.sh` the inputs of that release:

```bash
GEOFABRIK_DATE=261207 BDTOPO_EDITION=2026-09-15 \
  ./build.sh out https://github.com/head0/ostie-maps/releases/download/TAG 20261207
sha256sum out/luxembourg.pmtiles       # the "sha256" of the region in the release's catalogue.json
```

| Input | Where a build records it | How to ask for the same again |
| --- | --- | --- |
| Protomaps daily build | `build` in `catalogue.json` (and the tile metadata of each map: Protomaps version, date of the OpenStreetMap data) | third argument of `build.sh` |
| Geofabrik extracts (names) | `build` in the `meta` table of the names file: the date the extract states for its data | `GEOFABRIK_DATE=YYMMDD`, the date in Geofabrik's file name (an extract usually holds the data of the evening before) |
| BD TOPO edition | `attribution` of the region in `catalogue.json` | `BDTOPO_EDITION=YYYY-MM-DD` |
| Elevation source | `attribution` in the metadata of the relief and contours files | the region's `elevation` key; these sources carry no date (see below) |
| Tools | the list `build.sh` prints first and writes to `out/TOOLS`; the release notes carry it, with the commit of this repository | `install_pmtiles.sh`, `requirements.txt`, the Planetiler version in `sources/bdtopo.sh` |

What was measured (08/12/2026): two builds on one machine give the same SHA-256 for every product, with 4 processors or 1, today or under another date, in any folder; Planetiler gives the same file with 2 or 4 threads on a whole département (118 MB); a GitHub runner and another machine with the same tools give the same SHA-256 for the maps, the relief and the contours files.

What is not guaranteed:

- **Other tool versions.** The tiles are compressed by the tools (Pillow for relief, Python's zlib for contours, Java's for BD TOPO maps), SQLite lays out the names file, GDAL and tippecanoe compute the grid and the lines: another version of any of them can give other bytes for the same map. `pmtiles`, Planetiler (checked against a checksum) and the Python packages are pinned; GDAL, tippecanoe, `jq`, Python, SQLite and Java come from the runner (`ubuntu-24.04`, Java 25) and are only written in `TOOLS`. Two differences are known, and neither changes what the file holds:
  - *Python 3.12 or 3.13.* Each compressed block starts with a ten-byte gzip header whose last byte names the operating system: Python up to 3.12 writes `03` (Unix), Python 3.13 writes `FF` (unknown). A relief file differs by 2 bytes (its metadata and its tile index), a contours file by 2 bytes plus one per tile; the compressed data that follow are the same.
  - *SQLite version.* A names file carries the version of the SQLite that wrote it (bytes 96 to 99) and its pages are laid out differently (3.45 against 3.53: 9,000 bytes of a 380 kB file); the rows are the same.

  `python3 digest.py FILE` prints, beside the checksum of the bytes, a checksum of the content (pixels, uncompressed tiles, rows): it is the same on both sides of these differences. The workflows are the reference: a published file is the one built with the tools of its release notes.
- **Inputs that are gone.** Protomaps keeps a daily build for about a week (on 08/12/2026 the oldest was 02/12): after that, a map cut from it cannot be built again, only checked against the checksum in its catalogue. Geofabrik keeps its dated extracts for a limited time too. IGN keeps the past editions of BD TOPO (back to 2021).
- **Elevation sources without a date.** The Terrain Tiles, Copernicus GLO-30 and the Luxembourg LiDAR of 2024 are finished datasets read at a fixed address, but nothing in a file says which state of them it was made from; the RGE ALTI image service always answers with IGN's current data, so a region built from `rgealti` can change when IGN updates an area.
- **A build without its dates** takes the latest Protomaps build, extracts and BD TOPO edition: it is the same as another one only if nothing was published in between.

## One schema for every source

The app has one map style. It reads a fixed list of tile layers and attribute values, written in [`schema.json`](schema.json) (described in `docs/formats/map-tiles.md` in the [OSTIE repository](https://github.com/head0/OSTIE2)): the Protomaps basemap layers, restricted to what the style uses. OpenStreetMap maps already have that shape. Any other source is converted into it:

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

`check_schema.py` decodes every tile and applies the style's own filters; it fails if a layer of the style finds nothing. The *Check the pipeline* workflow runs it on every pull request, on the small area of `fixtures.json` (Schengen) built from each source (twice: see [Reproducing a build](#reproducing-a-build)), and attaches pictures of both maps.

## See a map (viewer)

[`viewer/`](viewer) is a page that shows a map file with the app's own style and fonts, as the phone does. It works offline.

```bash
(cd viewer && npm ci)          # once: fetches MapLibre GL JS and the PMTiles library
python3 viewer/serve.py out    # prints the address to open, one per map of the folder
```

Choose the map, and optionally the world map, the relief file (hillshade) and the contours file, in the form or in the address: `?map=luxembourg.pmtiles&relief=luxembourg.relief.pmtiles&contours=luxembourg.contours.pmtiles`. Add `&theme=night` or `&theme=red` to see the night map or the red night map, as the phone draws them (`viewer/style/night.json`, checked by `check_schema.py --check-schema`). The viewer gives the contours file to the style as the source `contours` and draws it with the app's `contours-layers.json`, just above the hillshade.

The style and fonts in `viewer/style` are a copy of the app's: after a change of style in the [OSTIE repository](https://github.com/head0/OSTIE2), run `viewer/sync-style.sh PATH_TO_OSTIE` (it copies `night.json` too: the night colours of D-77), then `python3 check_schema.py --print-schema > schema.json`.

`node viewer/screenshot.js out pictures luxembourg.pmtiles --view 12/49.61/6.13` saves pictures with a headless browser (needs Playwright) and fails if the map is blank or the page reports an error.

## Known limits

- **The base-map-only build is for the workshop PC.** `BASE_ONLY=1 build-region.sh REGION_ID` (or `BASE_ONLY=1 build-queue.sh ID...`) rebuilds only `<id>.pmtiles` of a region already built, from the BD TOPO edition its catalogue names, to take a change of the mapping file. Names, relief and contours do not depend on the base map and stay byte for byte; the checks run on the whole set, and only then the new map goes in place of the old one, which is moved to `out/_before-base-only/<id>` with its logs. `build.sh` alone has `BASE_ONLY=1` too (base maps, no catalogue); the *Build one region* workflow always builds whole.
- **Inputs that expire.** Protomaps keeps a daily build for about a week and Geofabrik its dated extracts for a limited time, so an old OpenStreetMap map cannot always be rebuilt byte for byte (see *Reproducing a build*).
- **The RGE ALTI service has no date:** a region built from `rgealti` can change when IGN updates an area.
- **A release file must be under 2 GB.** `send.py` refuses a bigger one; it is checked before anything is sent.
- **Releases are never cleaned up by `send.py`.** They pile up by design (the catalogue points into them); only *Publish maps* deletes old releases, and it refuses to run over the workshop's.

## Licences

- **Map data:** © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/). Tiles produced with [Protomaps](https://protomaps.com); names read from the [Geofabrik](https://download.geofabrik.de) extracts. Anyone showing these maps must credit OpenStreetMap; the OSTIE app does so on the map.
- **Map data of regions built from BD TOPO:** © [IGN](https://geoservices.ign.fr/bdtopo), BD TOPO®, under the [Licence Ouverte / Open Licence 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/). Their sea: OpenStreetMap's water polygons, © OpenStreetMap contributors, ODbL. The catalogue carries the credit line and the date of the data for each such region.
- **Elevation:** [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) on AWS Open Data (SRTM, EU-DEM and others); credits in their [attribution list](https://github.com/tilezen/joerd/blob/master/docs/attribution.md). For a region with an `elevation` key, the credit is written in its relief and contours files:
  - Luxembourg: LiDAR terrain model, Administration du cadastre et de la topographie, [CC0](https://creativecommons.org/publicdomain/zero/1.0/);
  - France: RGE ALTI®, IGN, [Licence Ouverte Etalab 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/);
  - elsewhere: Copernicus DEM GLO-30, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA; all rights reserved.
- **Scripts and workflow:** GPL-3.0, like OSTIE. See [LICENSE](LICENSE).
