"""outline.py: a region's outline from its official geometry, light enough for regions.json."""
import unittest

import outline


class OutlineTest(unittest.TestCase):
    def test_the_largest_piece_is_kept_closed_and_simplified(self):
        # A 1° square with a 0.001° bump on one side, and a small island off it.
        square = [[0, 0], [0.5, 0], [0.5005, 0.001], [0.501, 0], [1, 0], [1, 1], [0, 1], [0, 0]]
        island = [[2, 2], [2.1, 2], [2.1, 2.1], [2, 2]]
        geometry = {"type": "MultiPolygon", "coordinates": [[island], [square, [[0.2, 0.2], [0.3, 0.2], [0.2, 0.3], [0.2, 0.2]]]]}
        ring = outline.ring(geometry, tolerance=0.01)
        self.assertEqual(ring, [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]])

    def test_a_polygon_and_rounding(self):
        geometry = {"type": "Polygon", "coordinates": [[[0.123456, 0], [1, 0], [1, 1], [0.123456, 0]]]}
        self.assertEqual(outline.ring(geometry, tolerance=0.001), [[0.1235, 0], [1, 0], [1, 1], [0.1235, 0]])

    def test_the_bump_stays_when_the_tolerance_is_finer(self):
        square = [[0, 0], [0.5, 0], [0.5005, 0.02], [0.501, 0], [1, 0], [1, 1], [0, 1], [0, 0]]
        ring = outline.ring({"type": "Polygon", "coordinates": [square]}, tolerance=0.01)
        self.assertIn([0.5005, 0.02], ring)


if __name__ == "__main__":
    unittest.main()
