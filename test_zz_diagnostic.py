"""TEMPORARY: is the blur the same whole and by window, on the GDAL of CI? Always fails on purpose."""
import os
import unittest

import numpy

import contours
import elevation
import test_contours
from elevation import NODATA

SIZE = test_contours.SIZE


class Diagnostic(test_contours.Holes):
    def raw(self, folder, vrt, name, *window):
        out = os.path.join(folder, name)
        elevation.run("gdal_translate", "-q", "-of", "EHdr", "-ot", "Float32", *window, vrt, out)
        info = elevation.run("gdalinfo", "-json", out)
        import json
        width, height = json.loads(info)["size"]
        return numpy.fromfile(out, dtype="<f4").reshape(height, width)

    def report(self, name, terrain):
        import json
        from shapely.geometry import LineString
        folder, grid = self.grid(terrain)
        def lines(rows):
            out = []
            for path in contours.contour_files(grid, folder, 1.0, 5, rows):
                with open(path, encoding="utf-8") as f:
                    for line in f:
                        feature = json.loads(line)
                        out.append((feature["properties"]["ele"], feature["geometry"]["coordinates"]))
            return out
        once, strips = lines(10**9), lines(50)
        text = [f"{name}: whole {len(once)} lines, strips {len(strips)}"]
        for label, found in (("whole", once), ("strips", strips)):
            ones = [(e, p) for e, p in found if e == 950]
            text.append(f" {label}: {len(ones)} lines of 950 m: " + "; ".join(f"{len(p)} vertices {p[0]}..{p[-1]}" for e, p in ones))
            for e, p in ones[:1]:
                near = [(round(x, 2), round(y, 2)) for x, y in p if any(abs(y - s) < 6 for s in (250, 500, 750))]
                text.append(f"   vertices near the seams: {near[:24]}")
                text.append(f"   every 40th vertex: {[(round(x, 1), round(y, 1)) for x, y in p[::40]]}")
        return "\n".join(text)

    def test_report(self):
        y, x = numpy.mgrid[0:SIZE, 0:SIZE]
        holes = 800 + 300 * numpy.sin(x / 23.0) * numpy.cos(y / 31.0) + 4 * x + 60 * numpy.sin((x + y) / 9.0)
        holes[:, :40] = NODATA
        holes[95:125, 120:150] = NODATA
        plain = 800 + 300 * numpy.sin(x / 23.0) * numpy.cos(y / 31.0) + 4 * x
        self.fail("\n" + "\n".join([self.report("with holes", holes), self.report("no holes", plain)]))


if __name__ == "__main__":
    unittest.main()
