"""TEMPORARY: reports, on the GDAL of CI, where whole-grid and strip contours differ. Always fails on purpose."""
import json
import unittest
from unittest import mock

import numpy
from shapely.geometry import LineString

import contours
import test_contours
from elevation import NODATA

SIZE = test_contours.SIZE


class Diagnostic(test_contours.Holes):
    def lines_of(self, grid, folder, rows):
        out = []
        for path in contours.contour_files(grid, folder, 1.0, 5, rows):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    feature = json.loads(line)
                    out.append((feature["properties"]["ele"], LineString(feature["geometry"]["coordinates"])))
        return out

    def report(self, name, terrain, tol):
        folder, grid = self.grid(terrain)
        once = self.lines_of(grid, folder, 10**9)
        text = [f"{name}: whole {len(once)} lines"]

        def where(g):
            rows = [(1000 - y) / 5 for _, y in g.coords]
            cols = [x / 5 for x, _ in g.coords]
            seam = min(abs(r - s) for r in rows for s in (50, 100, 150))
            edge = min(min(rows), SIZE - max(rows), min(cols), SIZE - max(cols))
            holes = [(c, r) for c in range(SIZE) for r in range(SIZE) if not (terrain[r, c] != NODATA)] if (terrain == NODATA).any() else []
            hole = min((min(abs(c - hc), abs(r - hr)) for c, r in zip(cols, rows) for hc, hr in holes[::7]), default=999)
            return seam, edge, hole

        with mock.patch.object(contours, "OVERLAP_ROWS", 8):
            strips = self.lines_of(grid, folder, 50)
        free = list(strips)
        lost, worst = [], 0.0
        for e, g in once:
            best = min(((g.hausdorff_distance(g2), i) for i, (e2, g2) in enumerate(free) if e2 == e), default=(None, None))
            if best[0] is None or best[0] > tol:
                lost.append((e, g))
            else:
                worst = max(worst, best[0])
                free.pop(best[1])
        text.append(f" strips {len(strips)}; matched within {tol} m: worst matched distance {worst:.3f} m; whole lines unmatched {len(lost)}; strip lines unmatched {len(free)}")
        for tag, group in (("whole-only", lost), ("strips-only", free)):
            far = collections_counter = {"near a seam": 0, "near the grid edge": 0, "near a hole": 0, "elsewhere": 0}
            rest = []
            for e, g in group:
                seam, edge, hole = where(g)
                if edge < 6:
                    far["near the grid edge"] += 1
                elif hole < 8:
                    far["near a hole"] += 1
                elif seam < 6:
                    far["near a seam"] += 1
                else:
                    far["elsewhere"] += 1
                    rest.append((e, g, seam, edge, hole))
            text.append(f"  {tag}: {far}")
            for e, g, seam, edge, hole in rest[:6]:
                ring = "ring" if g.coords[0] == g.coords[-1] else "open"
                text.append(f"    {e:g} m {ring} {g.length:.0f} m seam {seam:.0f}px edge {edge:.0f}px hole {hole:.0f}px")
        return "\n".join(text)

    def test_report(self):
        y, x = numpy.mgrid[0:SIZE, 0:SIZE]
        holes = 800 + 300 * numpy.sin(x / 23.0) * numpy.cos(y / 31.0) + 4 * x + 60 * numpy.sin((x + y) / 9.0)
        holes[:, :40] = NODATA
        holes[95:125, 120:150] = NODATA
        plain = 800 + 300 * numpy.sin(x / 23.0) * numpy.cos(y / 31.0) + 4 * x
        out = [self.report("with holes", holes, 1.0), self.report("no holes", plain, 1.0)]
        self.fail("\n" + "\n".join(out))


if __name__ == "__main__":
    unittest.main()
