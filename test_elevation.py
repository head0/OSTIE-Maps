"""Unit tests of elevation.py that need no GDAL and no network: `python3 -m unittest`."""
import unittest

import numpy

import elevation
from elevation import NODATA


class Padding(unittest.TestCase):
    def setUp(self):
        # A grid of 20 × 30 pixels whose altitude differs on every row and column, in the middle of
        # 100 × 100 pixels the grid does not cover; one hole inside it (open sea).
        self.meters = numpy.full((100, 100), NODATA, dtype=numpy.float32)
        rows, columns = numpy.mgrid[0:20, 0:30]
        self.inside = (100 + 7 * rows + 3 * columns).astype(numpy.float32)
        self.inside[5, 5] = NODATA
        self.meters[40:60, 35:65] = self.inside

    def test_inside_is_unchanged_but_for_the_sea(self):
        filled = elevation.filled(self.meters)
        expected = numpy.where(self.inside == NODATA, 0, self.inside)
        numpy.testing.assert_array_equal(filled[40:60, 35:65], expected)

    def test_a_value_below_the_ground_is_a_hole(self):
        # The -99999 of the RGE ALTI service, if it reaches the grid undeclared, is open sea like a hole.
        self.meters[50, 50] = -99999
        filled = elevation.filled(self.meters)
        self.assertEqual(filled[50, 50], 0)

    def test_padding_is_flat_away_from_the_edge(self):
        # Rows (or columns) that repeat a sloped edge are shaded as stripes: away from the edge, one altitude.
        filled = elevation.filled(self.meters)
        far = numpy.ones(filled.shape, bool)
        far[40 - elevation.FLAT_AFTER : 60 + elevation.FLAT_AFTER, 35 - elevation.FLAT_AFTER : 65 + elevation.FLAT_AFTER] = False
        self.assertEqual(len(numpy.unique(filled[far])), 1)

    def test_padding_starts_at_the_edge(self):
        # No cliff where the grid ends: the first pixel out repeats the edge.
        filled = elevation.filled(self.meters)
        numpy.testing.assert_array_equal(filled[39, 35:65], self.inside[0])
        numpy.testing.assert_array_equal(filled[40:60, 34], numpy.where(self.inside[:, 0] == NODATA, 0, self.inside[:, 0]))


if __name__ == "__main__":
    unittest.main()
