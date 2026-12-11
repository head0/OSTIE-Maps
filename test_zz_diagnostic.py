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
        folder, grid = self.grid(terrain)
        vrt = contours.blurred(grid, folder, 5.0)
        whole = self.raw(folder, vrt, "whole.bil")
        text = [f"{name}: blurred whole {whole.shape}, nodata cells {(whole == NODATA).sum()}"]
        real = terrain != NODATA
        for first, last in ((0, 58), (42, 108), (92, 158), (142, 200)):
            window = self.raw(folder, vrt, f"w{first}.bil", "-srcwin", "0", str(first), str(SIZE), str(last - first))
            part = whole[first:last]
            both = (part != NODATA) & (window != NODATA)
            diff = numpy.where(both, abs(part - window), 0)
            by_row = diff.max(axis=1)
            differs = (part != NODATA) != (window != NODATA)
            text.append(
                f" rows {first}-{last}: max diff {diff.max():.4f} m; rows with diff > 0.001: "
                f"{[first + int(r) for r in numpy.flatnonzero(by_row > 0.001)][:14]}; nodata flags differ in {int(differs.sum())} cells"
            )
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
