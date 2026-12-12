"""Unit tests of elevation.py that need no GDAL and no network: `python3 -m unittest`."""
import os
import re
import tempfile
import threading
import time
import unittest
from unittest import mock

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


class Downloads(unittest.TestCase):
    def blocks(self, wanted=None, cache=None, short=False):
        """The files rgealti() gives for a box of about 4 × 3 blocks of 100 pixels, with a fake service; and how many ran at once."""
        state = {"now": 0, "most": 0, "urls": []}
        lock = threading.Lock()

        def download(url, path):
            width, height = (int(v) for v in re.search(r"WIDTH=(\d+)&HEIGHT=(\d+)", url).groups())
            with lock:
                state["now"] += 1
                state["most"] = max(state["most"], state["now"])
                state["urls"].append(url)
            time.sleep(0.05)
            with open(path, "wb") as f:
                f.write(bytes(width * height * 4 - (1 if short else 0)))
            with lock:
                state["now"] -= 1
            return True

        # Lambert-93 corners of a box that is 4 blocks wide and 3 high: x from 0 to 2000, y from 0 to 1500.
        points = "\n".join(f"{x} {y} 0" for x in (0, 2000) for y in (0, 1500))
        env = {"OSTIE_DOWNLOADS": str(wanted)} if wanted else {}
        if cache:
            env["IGN_CACHE"] = cache
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict("os.environ", env), \
                mock.patch.object(elevation, "RGEALTI_BLOCK", 100), mock.patch.object(elevation, "download", download), \
                mock.patch.object(elevation, "run", return_value=points):
            files, srs = elevation.rgealti((0, 0, 1, 1), folder)
        return files, state

    def test_blocks_come_in_order_and_three_at_a_time(self):
        files, state = self.blocks()
        self.assertGreaterEqual(len(files), 12)
        # Rows from the top, each from the left: the order the warp takes them in.
        places = [tuple(int(v) for v in re.search(r"rgealti_(-?\d+)_(-?\d+)\.bil", f).groups()) for f in files]
        self.assertEqual(places, sorted(places, key=lambda p: (-p[1], p[0])))
        self.assertEqual(state["most"], 3)

    def test_never_more_than_four_at_a_time(self):
        self.assertEqual(self.blocks(wanted=9)[1]["most"], 4)

    def test_one_at_a_time_when_asked(self):
        self.assertEqual(self.blocks(wanted=1)[1]["most"], 1)

    def test_kept_blocks_are_not_downloaded_again(self):
        with tempfile.TemporaryDirectory() as cache:
            first, again = self.blocks(cache=cache)[1], self.blocks(cache=cache)[1]
        self.assertGreaterEqual(len(first["urls"]), 12)
        self.assertEqual(again["urls"], [])

    def test_a_kept_block_that_is_not_whole_is_downloaded_again(self):
        with tempfile.TemporaryDirectory() as cache:
            self.blocks(cache=cache)
            folder = os.path.join(cache, "elevation")
            half = os.path.join(folder, sorted(os.listdir(folder))[0])
            with open(half, "r+b") as f:
                f.truncate(100)
            self.assertEqual(len(self.blocks(cache=cache)[1]["urls"]), 1)

    def test_a_short_answer_is_never_kept(self):
        with tempfile.TemporaryDirectory() as cache:
            with self.assertRaises(SystemExit):
                self.blocks(cache=cache, short=True)
            self.assertEqual([f for f in os.listdir(os.path.join(cache, "elevation")) if f.endswith(".bil")], [])


if __name__ == "__main__":
    unittest.main()
