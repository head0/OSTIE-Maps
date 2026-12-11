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
        folder, grid = self.grid(terrain)
        vrt = contours.blurred(grid, folder, 5.0)
        blur = self.raw(folder, vrt, "b.bil").astype(float)
        mask = blur != NODATA

        def error(ele, pts):
            """Largest |blurred value at a vertex - the line's elevation| (bilinear), over vertices with all four neighbours known."""
            worst = 0.0
            for x, y in pts:
                c, r = x / 5, (1000 - y) / 5
                c0, r0 = int(numpy.floor(c)), int(numpy.floor(r))
                if c0 < 0 or r0 < 0 or c0 + 1 >= SIZE or r0 + 1 >= SIZE or not mask[r0 : r0 + 2, c0 : c0 + 2].all():
                    continue
                fc, fr = c - c0, r - r0
                v = (blur[r0, c0] * (1 - fc) + blur[r0, c0 + 1] * fc) * (1 - fr) + (blur[r0 + 1, c0] * (1 - fc) + blur[r0 + 1, c0 + 1] * fc) * fr
                worst = max(worst, abs(v - ele))
            return worst

        text = [f"{name}:"]
        for label, rows in (("whole", 10**9), ("strips", 50)):
            errs = []
            for path in contours.contour_files(grid, folder, 1.0, 5, rows):
                with open(path, encoding="utf-8") as f:
                    for line in f:
                        feature = json.loads(line)
                        errs.append(error(feature["properties"]["ele"], feature["geometry"]["coordinates"]))
            errs = numpy.array(errs)
            text.append(f" {label}: {len(errs)} lines; error of the line against the blurred grid: max {errs.max():.3f} m, 99th percentile {numpy.percentile(errs, 99):.3f}, lines above 0.5 m: {(errs > 0.5).sum()}, above 2 m: {(errs > 2).sum()}")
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
