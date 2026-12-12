"""Cutting contour lines between strips and stitching them again: no GDAL needed (`python3 -m unittest`)."""
import unittest

import strips

# Strips along y: below 10, from 10 to 20, from 20 up.
BOUNDS = [10.0, 20.0]


def whole(points, pieces):
    """The pieces of one line from every strip, stitched: what a build gives."""
    done, partial = [], []
    for k in range(len(BOUNDS) + 1):
        for run, cut_start, cut_end in strips.runs(BOUNDS, k, points):
            (partial if cut_start or cut_end else done).append((1, run, cut_start, cut_end))
    return done + [(ele, run) for ele, run in strips.stitch(partial)]


def canonical(points):
    points = [tuple(p) for p in points]
    if points[0] == points[-1]:
        body = points[:-1]
        best = min((body[i:] + body[:i] for i in range(len(body))), key=lambda r: (r, r[::-1]))
        forward, backward = best + [best[0]], [best[0]] + best[:0:-1] + [best[0]]
        return min(tuple(forward), tuple(backward[: len(forward)]))
    return min(tuple(points), tuple(points[::-1]))


class Strips(unittest.TestCase):
    def check(self, points):
        got = whole(points, None)
        self.assertEqual(len(got), 1, got)
        self.assertEqual(canonical(got[0][1]), canonical(points))

    def test_a_line_inside_one_strip_is_kept_whole(self):
        self.assertEqual(strips.runs(BOUNDS, 1, [(0, 12), (1, 15), (2, 18)]), [([(0, 12), (1, 15), (2, 18)], False, False)])
        self.assertEqual(strips.runs(BOUNDS, 0, [(0, 12), (1, 15), (2, 18)]), [])

    def test_a_line_over_two_seams_is_one_line_again(self):
        self.check([(0, 5), (1, 9), (2, 13), (3, 17), (4, 22), (5, 25)])

    def test_a_line_that_leaves_a_strip_and_comes_back(self):
        self.check([(0, 12), (1, 18), (2, 23), (3, 26), (4, 19), (5, 14), (6, 8), (7, 11)])

    def test_a_ring_over_a_seam_is_a_ring_again(self):
        ring = [(0, 5), (4, 5), (4, 15), (0, 15), (0, 5)]
        got = whole(ring, None)
        self.assertEqual(len(got), 1, got)
        self.assertEqual(canonical(got[0][1]), canonical(ring))

    def test_a_ring_over_two_seams_with_the_start_in_the_middle(self):
        ring = [(2, 12), (4, 18), (3, 24), (0, 24), (-1, 18), (-3, 8), (0, 4), (3, 8), (2, 12)]
        got = whole(ring, None)
        self.assertEqual(len(got), 1, got)
        self.assertEqual(canonical(got[0][1]), canonical(ring))

    def test_a_ring_inside_one_strip_is_not_cut(self):
        ring = [(0, 12), (4, 12), (4, 16), (0, 16), (0, 12)]
        self.assertEqual(strips.runs(BOUNDS, 1, ring), [(ring, False, False)])

    def test_a_shared_vertex_that_differs_in_its_last_bits_still_joins(self):
        line = [(0.0, 5.0), (1.0, 9.0), (2.0, 13.0), (3.0, 17.0)]
        pieces = []
        for k in range(3):
            for run, cut_start, cut_end in strips.runs(BOUNDS, k, line):
                # The next strip computed the shared vertex a hair away.
                run = [(x + 3e-10, y - 2e-10) if i == 0 and cut_start else (x, y) for i, (x, y) in enumerate(run)]
                pieces.append((1, run, cut_start, cut_end))
        got = strips.stitch(pieces)
        self.assertEqual(len(got), 1)
        self.assertEqual(strips.stitch.alone, 0)
        self.assertEqual(len(got[0][1]), 4)

    def test_a_run_with_no_other_half_is_counted(self):
        strips.stitch([(1, [(0.0, 9.0), (1.0, 11.0)], False, True)])
        self.assertEqual(strips.stitch.alone, 1)

    def test_the_segment_over_a_seam_belongs_to_one_strip(self):
        line = [(0, 9), (1, 11)]
        owners = [k for k in range(3) if strips.runs(BOUNDS, k, line)]
        self.assertEqual(owners, [0])


if __name__ == "__main__":
    unittest.main()
