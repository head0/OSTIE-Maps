# IGN BD TOPO into the OSTIE tile schema

How each BD TOPO class becomes what the app's style reads. The mapping itself is [`bdtopo.yml`](bdtopo.yml) (read by [Planetiler](https://github.com/onthegomap/planetiler)); this page is its summary. The target, per layer, is in [`../schema.json`](../schema.json) and `docs/formats/map-tiles.md` in the OSTIE repository.

- **Data:** BD TOPO® 3.5, "tous thèmes" GeoPackage per département, Lambert-93, from `https://data.geopf.fr/telechargement/resource/BDTOPO` (Atom feed; `?zone=D057&format=GPKG` lists the editions of one département). Four editions a year. Moselle, edition 2026-09-15: 376 MB to download, 2.3 GB unpacked.
- **Licence:** Licence Ouverte / Open Licence 2.0 (Etalab). Credit: `© IGN, BD TOPO® <edition date>`.
- Only objects `En service` are taken (buildings: also `En ruine`).

| Tile layer | BD TOPO table and classes | `kind` (`kind_detail`) | From zoom |
| --- | --- | --- | --- |
| `earth` | `departement` | `earth` | 0 |
| `landcover` | `zone_de_vegetation`: Forêt fermée (feuillus, conifères, mixte), Forêt ouverte | `forest` | 4 to 7 only |
| `landuse` | `zone_de_vegetation`: Bois | `wood` | 8 |
| | `zone_de_vegetation`: Forêt fermée…, Forêt ouverte, Peupleraie | `forest` | 8 |
| | `parc_ou_reserve`: Réserve naturelle, Réserve biologique | `nature_reserve` | 8 |
| `water` (areas) | `surface_hydrographique`, not underground; `name` = name of the lake (`cpx_toponyme_de_plan_d_eau`) | `water` | 6 |
| `water` (lines) | `troncon_hydrographique`, not underground, not Conduit buse, Aqueduc, Ecoulement karstique; `name` = `cpx_toponyme_de_cours_d_eau` | `canal` (nature Canal), `river` (15 m wide or more), else `stream` | 9 for canals and rivers, 13 |
| `buildings` | `batiment` | `building` | 14 |
| `roads` | `troncon_de_route`: Type autoroutier, importance 1 | `highway` (`motorway`) | 6 |
| | Bretelle, importance 1 | `highway` (`motorway_link`) | 6 |
| | Type autoroutier of importance 2; Route à 1 or 2 chaussées and Rond-point of importance 1 | `major_road` (`trunk`) | 6 or 7 |
| | Route à 1 or 2 chaussées, Rond-point: importance 2 / 3 / 4 | `major_road` (`primary` / `secondary` / `tertiary`) | 7 / 9 / 9 |
| | Bretelle: importance 2 / 3 / 4 | `major_road` (`trunk_link` / `secondary_link` / `tertiary_link`) | 7 / 9 / 9 |
| | the same natures: importance 5 / 6 | `minor_road` (`residential` / `service`) | 12 / 13 |
| | Route empierrée, Chemin | `path` (`track`) | 12 |
| | Sentier / Escalier | `path` (`path` / `steps`) | 13 |
| | `troncon_de_voie_ferree`: LGV, Voie ferrée principale / the others | `rail` (`rail`) | 8 / 13 |
| | road `name` = `nom_voie_ban_gauche`, else `cpx_toponyme_route_nommee` | | 14 |
| `boundaries` | `region` / `departement` / `commune` (as areas, see below) | `region` / `county` / `locality` | 3 / 8 / 10 |
| `places` | `commune`: `nom_officiel`, `population_rank` from `population` (1 under 200 … 9 from 100,000, 12 from a million) | `locality` | 6 to 11 by population, until zoom 11 |
| | `zone_d_habitation`: `toponyme`, `population_rank` 4 / 3 / 2 / 1 for importance 1 / 2 / 3–4 / 5–6 | `locality` | 12, 13 or 14 by importance |
| | `lieu_dit_non_habite`: `toponyme`, `population_rank` 1 | `locality` | 14 |
| | `region`: `nom_officiel` | `region` | 5 to 8 |

## What does not match OpenStreetMap maps, and why

- **Road classes** come from `importance` (1 to 6), IGN's own ranking of how much a road links places, not from the administrative class. Yellow and orange roads can differ from an OpenStreetMap map of the same place.
- **Boundaries** are written as areas: BD TOPO has no limit lines and a mapping file cannot turn an area into its outline. The style draws the outline. A limit between two communes is drawn twice, which makes its dashes look almost solid. Fix when it matters: derive the lines once with GDAL before Planetiler.
- **Places** below zoom 12 are the communes (with their real population, label inside the commune's area); from zoom 12 they are the inhabited places where they stand, ranked by `importance`, which does not tell a city from a large village.
- **No `park`** in `landuse`: BD TOPO has no class for town parks that could be told from squares and car parks.
- **No country name** (`places`, `kind` = `country`), and nothing outside France: a region across the border is built from one source (ADR 0001).
- **Regional nature parks and Natura 2000 sites** are left out: they cover whole districts and the style would paint them green.
- **One département per region** for now: the mapping reads one GeoPackage. A region over several départements needs them merged first (not done).
- **The region's rectangle, not its polygon**, limits a BD TOPO map (`--bounds`).
- Roads and streams are written piece by piece, short pieces included, at every zoom: Planetiler's line merging left holes in the roads at zoom 15 with this data, and its default of dropping pieces shorter than a pixel left holes at zoom 12. Tiles are a little heavier for it.
