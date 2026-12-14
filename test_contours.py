"""Contours of a grid with holes (no data), through GDAL: skipped where GDAL is not installed."""
import json
import os
import pickle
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
        elevation.run("gdal_translate", "-q", "-of", "GTiff", "-a_nodata", nodata, *(["-a_srs", "EPSG:3857", "-mo", "AREA_OR_POINT=Point"] if place else []),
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

    def differences(self, grid, folder, rows_a, rows_b):
        """Lines made with strips of rows_a rows and with strips of rows_b rows (10**9 = one pass): (counts, lines of
        one with no match in the other, and the reverse). Two lines match when they have the same elevation and are
        within SAME_LINE metres of each other all along. A seam that broke, shifted or doubled a line would show."""
        def all_lines(rows):
            found = []
            for path in contours.contour_files(grid, folder, 1.0, 5, rows):
                with open(path, encoding="utf-8") as f:
                    for line in f:
                        feature = json.loads(line)
                        found.append((feature["properties"]["ele"], LineString(feature["geometry"]["coordinates"])))
            return found

        def unmatched(lines, others):
            free = list(others)
            lost = []
            for e, g in lines:
                near = next((i for i, (e2, g2) in enumerate(free) if e2 == e and g.hausdorff_distance(g2) <= SAME_LINE), None)
                if near is None:
                    lost.append((e, len(g.coords), round(g.length, 1), tuple(round(v, 1) for v in g.coords[0])))
                else:
                    free.pop(near)
            return lost[:12]

        first, second = all_lines(rows_a), all_lines(rows_b)
        self.assertGreater(len(first), 40)
        self.maxDiff = None
        self.assertEqual((len(first), unmatched(first, second), unmatched(second, first)), (len(second), [], []))

    def same_lines(self, grid, folder):
        self.differences(grid, folder, 50, 70)  # the seams are not in the same places
        self.differences(grid, folder, 50, 10**9)

    def test_the_lines_drawn_are_those_of_the_blurred_grid(self):
        # One strip, the whole grid: GDAL (3.8 at least) then copies the blurred VRT with its kernel read past its end,
        # and the lines came out a pixel off, another way at each run. The build must draw what the blurred grid holds.
        y, x = numpy.mgrid[0:SIZE, 0:SIZE]
        terrain = 800 + 300 * numpy.sin(x / 23.0) * numpy.cos(y / 31.0) + 4 * x
        folder, grid = self.grid(terrain)
        expected = self.lines(terrain)
        built = []
        for path in contours.contour_files(grid, folder, 1.0, 5):
            with open(path, encoding="utf-8") as f:
                built += [json.loads(line.lstrip("\x1e")) for line in f]
        self.assertEqual(
            sorted((f["properties"]["ele"], [(px / 5, SIZE - py / 5) for px, py in f["geometry"]["coordinates"]]) for f in built),
            sorted((ele, points) for ele, points in expected),
        )

    def test_strips_give_the_lines_of_the_whole_grid(self):
        # Hills and a valley whose lines cross the seams between strips of 50 rows, rings that a seam cuts,
        # a strip with no data and a hole: the lines are the same wherever the seams are.
        y, x = numpy.mgrid[0:SIZE, 0:SIZE]
        terrain = 800 + 300 * numpy.sin(x / 23.0) * numpy.cos(y / 31.0) + 4 * x + 60 * numpy.sin((x + y) / 9.0)
        terrain[:, :40] = NODATA
        terrain[95:125, 120:150] = NODATA
        folder, grid = self.grid(terrain)
        self.same_lines(grid, folder)

    def test_what_the_strips_hand_back_does_not_hold_the_lines(self):
        # On Grand Est the parent held the points of every run cut at a seam: 22 to 25 GB, whatever the number of
        # workers. The strips must write those runs to disk and hand back only where they are and where they end.
        y, x = numpy.mgrid[0:SIZE, 0:SIZE]
        terrain = 800 + 4 * x + 20 * numpy.sin(y / 17.0)  # lines running across every seam
        folder, grid = self.grid(terrain)
        handed = []

        class InProcess:
            def __init__(self, max_workers):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def map(self, function, jobs):
                for result in map(function, jobs):
                    handed.append(len(pickle.dumps(result)))
                    yield result

        with mock.patch.object(contours, "ProcessPoolExecutor", InProcess):
            files = contours.contour_files(grid, folder, 1.0, 5, 40)
        written = sum(os.path.getsize(path) for path in files)
        self.assertGreater(written, 100_000)
        # Lines that travel with their points are about half the size of the lines written; their whereabouts are a tenth.
        self.assertLess(sum(handed), written / 4, f"{sum(handed)} bytes handed back for {written} bytes of lines")

    def test_a_grid_in_web_mercator_gives_lines_in_degrees_whole_or_in_strips(self):
        # As in the build: the grid says it is EPSG:3857; the lines come out in longitude and latitude, where they are.
        y, x = numpy.mgrid[0:SIZE, 0:SIZE]
        terrain = 800 + 300 * numpy.sin(x / 23.0) * numpy.cos(y / 31.0) + 4 * x
        folder, grid = self.grid(terrain, place=(667916.9, 6274861.0))  # 6.0° E, 49.0° N, about
        self.same_lines(grid, folder)
        with mock.patch.object(contours, "STRIP_ROWS", 50):
            found = list(contours.lines(grid, folder, 1.5, 5))
        self.assertGreater(len(found), 20)
        for _, text in found[:5]:
            lon, lat = json.loads(text)["geometry"]["coordinates"][0]
            self.assertTrue(5.9 < lon < 6.1 and 48.9 < lat < 49.1, (lon, lat))


if __name__ == "__main__":
    unittest.main()

