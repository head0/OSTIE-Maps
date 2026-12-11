"""regions.json: each region has its place in the app's list (D-82), as group ids from the top."""
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


class RegionsTest(unittest.TestCase):
    def test_every_region_has_a_group(self):
        with open(os.path.join(HERE, "regions.json"), encoding="utf-8") as handle:
            regions = json.load(handle)["regions"]
        for region in regions:
            group = region.get("group")
            self.assertIsInstance(group, list, region["id"])
            self.assertTrue(group, region["id"])
            for gid in group:
                self.assertRegex(gid, re.compile(r"^[a-z0-9-]+$"), region["id"])


if __name__ == "__main__":
    unittest.main()
