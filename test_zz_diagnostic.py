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
        real = terrain != NODATA
        once = self.lines_of(grid, folder, 10**9)
        text = [f"{name}: whole {len(once)} lines"]
        for overlap in (8, 40):
            with mock.patch.object(contours, "OVERLAP_ROWS", overlap):
                strips = self.lines_of(grid, folder, 50)
            free = list(strips)
            lost = []
            for e, g in once:
                i = next((i for i, (e2, g2) in enumerate(free) if e2 == e and g.hausdorff_distance(g2) <= tol), None)
                if i is None:
                    lost.append((e, g))
                else:
                    free.pop(i)
            def where(g):
                rows = [(1000 - y) / 5 for _, y in g.coords]
                cols = [x / 5 for x, _ in g.coords]
                seam = min(abs(r - s) for r in rows for s in (50, 100, 150))
                edge = min(min(rows), SIZE - max(rows), min(cols), SIZE - max(cols))
                hole = min(
                    (abs(c - hc) + abs(r - hr) for c, r in zip(cols, rows) for hc, hr in ((40, 50), (135, 110))), default=0
                )
                return f"seam {seam:.0f}px edge {edge:.0f}px hole~{hole:.0f}px"
            text.append(
                f" overlap {overlap}, tolerance {tol} m: strips {len(strips)}; whole lines with no match {len(lost)}; strip lines unmatched {len(free)}"
            )
            for e, g in lost[:10]:
                ring = "ring" if g.coords[0] == g.coords[-1] else "open"
                text.append(f"   whole-only {e:g} m {ring} {g.length:.0f} m, {where(g)}")
            for e, g in free[:6]:
                ring = "ring" if g.coords[0] == g.coords[-1] else "open"
                text.append(f"   strips-only {e:g} m {ring} {g.length:.0f} m, {where(g)}")
        return "\n".join(text)

    def test_report(self):
        y, x = numpy.mgrid[0:SIZE, 0:SIZE]
        holes = 800 + 300 * numpy.sin(x / 23.0) * numpy.cos(y / 31.0) + 4 * x + 60 * numpy.sin((x + y) / 9.0)
        holes[:, :40] = NODATA
        holes[95:125, 120:150] = NODATA
        plain = 800 + 300 * numpy.sin(x / 23.0) * numpy.cos(y / 31.0) + 4 * x
        out = [self.report("with holes", holes, 0.01), self.report("no holes", plain, 0.01)]
        self.fail("\n" + "\n".join(out))


if __name__ == "__main__":
    unittest.main()
