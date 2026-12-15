"""The `is_tunnel` key of the BD TOPO map: written on what BD TOPO places below ground, and on nothing else.

Builds a map of a few made-up BD TOPO lines with Planetiler (the mapping file is what is under test), so it
needs GDAL's ogr2ogr, Java and the Planetiler jar: skipped without PLANETILER_JAR, set by the CI workflow.
"""
import gzip
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile

import mapbox_vector_tile
from pmtiles.reader import MmapSource, all_tiles

HERE = os.path.dirname(os.path.abspath(__file__))
JAR = os.environ.get("PLANETILER_JAR", "")
ROAD = {"nature": "Route à 1 chaussée", "importance": "5", "etat_de_l_objet": "En service"}


def line(name, y, **props):
    """A line 400 m long near the Marseille tunnels, in Lambert-93, that no other line touches."""
    return {
        "type": "Feature",
        "properties": {**ROAD, "nom_voie_ban_gauche": name, **props},
        "geometry": {"type": "LineString", "coordinates": [[892000, 6247000 + y], [892400, 6247000 + y]]},
    }


def layer(name, features):
    return {"type": "FeatureCollection", "name": name, "features": features}


@unittest.skipUnless(JAR and os.path.exists(JAR) and shutil.which("java") and shutil.which("ogr2ogr"), "no Planetiler or GDAL here")
class Tunnels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, folder)
        roads = layer("troncon_de_route", [
            line("tunnel", 0, position_par_rapport_au_sol="-1"),
            line("deep", 100, position_par_rapport_au_sol="-4"),
            line("ground", 200, position_par_rapport_au_sol="0"),
            line("bridge", 300, position_par_rapport_au_sol="1"),
            line("ford", 400, position_par_rapport_au_sol="Gué ou radier"),
            line("underpass path", 500, position_par_rapport_au_sol="-1", nature="Sentier"),
            line("path", 600, position_par_rapport_au_sol="0", nature="Sentier"),
        ])
        rails = layer("troncon_de_voie_ferree", [
            {"type": "Feature", "properties": {"nature": "Métro", "etat_de_l_objet": "En service", "position_par_rapport_au_sol": p},
             "geometry": {"type": "LineString", "coordinates": [[892000, 6247700 + y], [892400, 6247700 + y]]}}
            for y, p in ((0, "-1"), (100, "0"))
        ])
        gpkg = os.path.join(folder, "bdtopo.gpkg")
        for data in (roads, rails):
            path = os.path.join(folder, data["name"] + ".geojson")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
            subprocess.run(["ogr2ogr", "-q", "-f", "GPKG", "-update", "-append", "-a_srs", "EPSG:2154", gpkg, path,
                            "-nln", data["name"]], check=True)  # fmt: skip
        # The sea is read from a zipped shapefile; one square of it is enough.
        sea = os.path.join(folder, "sea.geojson")
        with open(sea, "w", encoding="utf-8") as f:
            json.dump(layer("sea", [{"type": "Feature", "properties": {}, "geometry": {
                "type": "Polygon", "coordinates": [[[5.0, 43.0], [5.1, 43.0], [5.1, 43.1], [5.0, 43.1], [5.0, 43.0]]]}}]), f)
        shp = os.path.join(folder, "shp")
        subprocess.run(["ogr2ogr", "-q", "-f", "ESRI Shapefile", shp, sea, "-nln", "water_polygons", "-a_srs", "EPSG:4326"], check=True)
        water = os.path.join(folder, "water.zip")
        with zipfile.ZipFile(water, "w") as z:
            for name in os.listdir(shp):
                z.write(os.path.join(shp, name), name)
        out = os.path.join(folder, "out.pmtiles")
        subprocess.run(["java", "-jar", JAR, os.path.join(HERE, "sources", "bdtopo.yml"), f"--bdtopo={gpkg}", f"--water={water}",
                        "--bounds=5.3,43.2,5.5,43.4", "--minzoom=14", "--maxzoom=14", f"--output={out}", "--force",
                        f"--tmpdir={os.path.join(folder, 'tmp')}"], check=True, capture_output=True, cwd=folder)  # fmt: skip
        cls.roads, cls.rails = {}, set()
        with open(out, "rb") as f:
            for _, data in all_tiles(MmapSource(f)):
                for ft in mapbox_vector_tile.decode(gzip.decompress(data)).get("roads", {}).get("features", []):
                    p = ft["properties"]
                    if p["kind"] == "rail":
                        cls.rails.add(p.get("is_tunnel"))
                    else:
                        cls.roads[p.get("name")] = p

    def test_what_is_below_ground_has_the_key(self):
        for name in ("tunnel", "deep", "underpass path"):
            self.assertIs(self.roads[name].get("is_tunnel"), True, name)

    def test_the_rest_has_no_key_at_all(self):
        for name in ("ground", "bridge", "ford", "path"):
            self.assertNotIn("is_tunnel", self.roads[name], name)

    def test_rails_follow_the_same_rule(self):
        self.assertEqual(self.rails, {True, None})  # the two rails: one below ground has the key, the other nothing


if __name__ == "__main__":
    unittest.main()
