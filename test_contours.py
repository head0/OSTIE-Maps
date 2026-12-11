"""Contours of a grid with holes (no data), through GDAL: skipped where GDAL is not installed."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import numpy
from shapely.geometry import LineString

import contours
import elevation
from elevation import NODATA

SIZE = 200
NEAR = 6  # pixels: more than twice the reach of the blur
SAME_LINE = 1.0  # metres
SMALL_RING = 250  # metres


@unittest.skipUnless(shutil.which("gdal_contour") and shutil.which("gdal_translate"), "GDAL is not installed")  # and shapely, with check.py
class Holes(unittest.TestCase):
    def grid(self, meters, nodata=NODATA, place=None):
        """A folder and the GeoTIFF of the altitudes in it, as the build reads them."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        meters.astype(numpy.float32).tofile(os.path.join(folder, "g.bil"))
        with open(os.path.join(folder, "g.hdr"), "w", encoding="ascii") as f:
            f.write(
                f"NROWS {SIZE}\nNCOLS {SIZE}\nNBANDS 1\nNBITS 32\nPIXELTYPE FLOAT\nBYTEORDER I\nLAYOUT BIL\n"
                f"ULXMAP {place[0] if place else 2.5}\nULYMAP {place[1] if place else SIZE * 5 - 2.5}\nXDIM 5\nYDIM 5\nNODATA {nodata}\n"
            )
        grid = os.path.join(folder, "g.tif")
        elevation.run("gdal_translate", "-q", "-of", "GTiff", "-a_nodata", nodata, *(["-a_srs", "EPSG:3857"] if place else []),
                      os.path.join(folder, "g.bil"), grid)  # fmt: skip
        return folder, grid

    def lines(self, meters, nodata=NODATA):
        """(elevation, [(column, row) in pixels]) of every contour line of the grid, drawn as the build does."""
        folder, grid = self.grid(meters, nodata)
        raw = os.path.join(folder, "c.geojsons")
        elevation.run("gdal_contour", "-q", "-i", 5, "-a", "ele", "-f", "GeoJSONSeq",
                      contours.blurred(grid, folder, 5.0), raw)  # fmt: skip
        with open(raw, encoding="utf-8") as f:
            features = [json.loads(line.lstrip("\x1e")) for line in f]
        return [(ft["properties"]["ele"], [(x / 5, SIZE - y / 5) for x, y in ft["geometry"]["coordinates"]]) for ft in features]

    def test_no_line_is_drawn_in_or_at_the_edge_of_a_hole(self):
        # A slope, 500 m at the corner, with a strip of no data at the left (a country past the border)
        # and a hole in the middle (the sea): every line must lie where the slope has its elevation.
        y, x = numpy.mgrid[0:SIZE, 0:SIZE]
        grid = 500 + 3 * x + 2 * y
        real = numpy.ones(grid.shape, bool)
        real[:, :60] = False
        real[100:120, 120:140] = False
        found = self.lines(numpy.where(real, grid, NODATA))
        self.assertTrue(found)
        low, high = grid[real].min(), grid[real].max()
        for ele, points in found:
            self.assertTrue(low <= ele <= high, f"a line of {ele} m, the ground goes from {low} to {high} m")
            for x, y in points:
                # Next to a hole the blur only sees one side and the line is a little off: the range above is
                # the rule there. Away from it (more than the blur reaches) the line is where the slope says.
                c, r = round(x), round(y)
                if not real[max(r - NEAR, 0) : r + NEAR + 1, max(c - NEAR, 0) : c + NEAR + 1].all():
                    continue
                # Pixel units, the centre of a pixel at its column and row: the line follows the slope.
                self.assertAlmostEqual(500 + 3 * x + 2 * y, ele, delta=6, msg=f"{ele} m at {x}, {y}")

    def test_a_value_below_the_ground_that_is_not_declared_as_no_data_draws_no_line(self):
        # The grid of Grand Est held lines at -47,800 m: values like -99999 (the no-data of the RGE ALTI service)
        # that the grid does not declare, blurred into their neighbours. Nothing below the ground may be drawn.
        y, x = numpy.mgrid[0:SIZE, 0:SIZE]
        grid = 500 + 3 * x + 2 * y
        real = numpy.ones(grid.shape, bool)
        real[:, :60] = False
        real[100:120, 120:140] = False
        found = self.lines(numpy.where(real, grid, -99999))
        self.assertTrue(found)
        low, high = grid[real].min(), grid[real].max()
        for ele, _ in found:
            self.assertTrue(low <= ele <= high, f"a line of {ele} m, the ground goes from {low} to {high} m")

    @staticmethod
    def near_the_edge_or_a_hole(real, x0, y0):
        """A test of a line's points: is one of them within NEAR pixels of the grid's edge or of a hole?

        (x0, y0): the map coordinates of the centre of the top left pixel; a pixel is 5 m.
        """
        def near(points):
            for px, py in points:
                c, r = round((px - x0) / 5), round((y0 - py) / 5)
                if c < NEAR or r < NEAR or c >= real.shape[1] - NEAR or r >= real.shape[0] - NEAR:
                    return True
                if not real[r - NEAR : r + NEAR + 1, c - NEAR : c + NEAR + 1].all():
                    return True
            return False

        return near

    def differences(self, grid, folder, avoid=None):
        """(lines one pass gives, lines strips give, those of one pass with no match in the strips, and the reverse).

        Two lines match when they have the same elevation and are within SAME_LINE metres of each other all
        along: GDAL 3.8 blurs a little differently (a few decimetres) according to the window it reads. A seam
        that broke, shifted or doubled a line would show as a line with no match, or as another count.
        A small ring (under SMALL_RING metres) that barely crosses a level can appear or not from one window
        to the next with a blur that differs by decimetres: those are left out, with the lines near holes.
        `avoid`: a function of a line's points; the lines it is true for are left out of both.
        """
        def all_lines(rows):
            found = []
            for path in contours.contour_files(grid, folder, 1.0, 5, rows):
                with open(path, encoding="utf-8") as f:
                    for line in f:
                        feature = json.loads(line)
                        points = feature["geometry"]["coordinates"]
                        small_ring = points[0] == points[-1] and LineString(points).length < SMALL_RING
                        if not (small_ring or (avoid and avoid(points))):
                            found.append((feature["properties"]["ele"], LineString(points)))
            return found

        def unmatched(lines, others):
            free = [(e, g) for e, g in others]
            lost = []
            for e, g in lines:
                near = next((i for i, (e2, g2) in enumerate(free) if e2 == e and g.hausdorff_distance(g2) <= SAME_LINE), None)
                if near is None:
                    lost.append((e, len(g.coords), round(g.length, 1), tuple(round(v, 1) for v in g.coords[0])))
                else:
                    free.pop(near)
            return lost[:12]

        once, in_strips = all_lines(10**9), all_lines(50)
        self.assertGreater(len(once), 15)
        return len(once), len(in_strips), unmatched(once, in_strips), unmatched(in_strips, once)

    def test_strips_give_the_lines_of_the_whole_grid(self):
        # Hills and a valley whose lines cross the seams between strips of 50 rows, rings that a seam cuts,
        # a strip with no data and a hole: the lines are the same, one pass or four. Next to the edge of the
        # grid and to the no data (within the reach of the blur) GDAL 3.8 blurs a little differently when it
        # reads the grid in other windows, which is GDAL's blur and not the seams: those lines are left out.
        y, x = numpy.mgrid[0:SIZE, 0:SIZE]
        terrain = 800 + 300 * numpy.sin(x / 23.0) * numpy.cos(y / 31.0) + 4 * x + 60 * numpy.sin((x + y) / 9.0)
        terrain[:, :40] = NODATA
        terrain[95:125, 120:150] = NODATA
        folder, grid = self.grid(terrain)
        near = self.near_the_edge_or_a_hole(terrain != NODATA, 0, SIZE * 5)

        n_once, n_strips, only_once, only_strips = self.differences(grid, folder, near)
        self.maxDiff = None
        self.assertEqual((n_once, only_once, only_strips), (n_strips, [], []))

    def test_a_grid_in_web_mercator_gives_lines_in_degrees_whole_or_in_strips(self):
        # As in the build: the grid says it is EPSG:3857; the lines come out in longitude and latitude, where they are.
        y, x = numpy.mgrid[0:SIZE, 0:SIZE]
        terrain = 800 + 300 * numpy.sin(x / 23.0) * numpy.cos(y / 31.0) + 4 * x
        folder, grid = self.grid(terrain, place=(667916.9, 6274861.0))  # 6.0° E, 49.0° N, about
        near = self.near_the_edge_or_a_hole(numpy.ones(terrain.shape, bool), 667916.9, 6274861.0)
        n_once, n_strips, only_once, only_strips = self.differences(grid, folder, near)
        self.maxDiff = None
        self.assertEqual((n_once, only_once, only_strips), (n_strips, [], []))
        with mock.patch.object(contours, "STRIP_ROWS", 50):
            found = list(contours.lines(grid, folder, 1.5, 5))
        self.assertGreater(len(found), 20)
        for _, text in found[:5]:
            lon, lat = json.loads(text)["geometry"]["coordinates"][0]
            self.assertTrue(5.9 < lon < 6.1 and 48.9 < lat < 49.1, (lon, lat))


if __name__ == "__main__":
    unittest.main()

