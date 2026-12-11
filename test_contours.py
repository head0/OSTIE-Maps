"""Contours of a grid with holes (no data), through GDAL: skipped where GDAL is not installed."""
import json
import os
import shutil
import tempfile
import unittest

import numpy

import contours
import elevation
from elevation import NODATA

SIZE = 200
NEAR = 6  # pixels: more than twice the reach of the blur


@unittest.skipUnless(shutil.which("gdal_contour") and shutil.which("gdal_translate"), "GDAL is not installed")
class Holes(unittest.TestCase):
    def lines(self, meters, nodata=NODATA):
        """(elevation, [(column, row) in pixels]) of every contour line of the grid, drawn as the build does."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        meters.astype(numpy.float32).tofile(os.path.join(folder, "g.bil"))
        with open(os.path.join(folder, "g.hdr"), "w", encoding="ascii") as f:
            f.write(
                f"NROWS {SIZE}\nNCOLS {SIZE}\nNBANDS 1\nNBITS 32\nPIXELTYPE FLOAT\nBYTEORDER I\nLAYOUT BIL\n"
                f"ULXMAP 2.5\nULYMAP {SIZE * 5 - 2.5}\nXDIM 5\nYDIM 5\nNODATA {nodata}\n"
            )
        grid = os.path.join(folder, "g.tif")
        elevation.run("gdal_translate", "-q", "-of", "GTiff", "-a_nodata", nodata,
                      os.path.join(folder, "g.bil"), grid)  # fmt: skip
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


if __name__ == "__main__":
    unittest.main()

