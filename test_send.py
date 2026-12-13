"""send.py: the catalogue that would be published, and the regions it refuses. No GitHub, no network."""
import hashlib
import json
import os
import tempfile
import unittest
from unittest import mock

import send

BASE = "https://maps.test/releases/download/maps-new"


def entry(rid, group=None, url="https://maps.test/releases/download/maps-old", size=3):
    part = lambda name: {"file": name, "url": f"{url}/{name}", "bytes": size, "sha256": "x"}
    out = {"id": rid, "name": rid.title(), **part(f"{rid}.pmtiles"), "bbox": [0, 0, 1, 1], "maxzoom": 15,
           "names": part(f"{rid}.names"), "relief": part(f"{rid}.relief.pmtiles")}
    if group:
        out["group"] = group
    return out


def catalogue(*regions, build="20261201"):
    return {"format": "ostie-map-catalogue", "version": "1", "build": build, "attribution": "© OSM",
            "regions": list(regions), "world": {"id": "world", "file": "world.pmtiles", "url": "kept"}}


class Merge(unittest.TestCase):
    def test_a_new_region_is_added_and_the_others_stay_as_they_were(self):
        published = catalogue(entry("luxembourg"), entry("provence", ["france"]))
        merged = send.merge(published, [entry("grand-est", ["france"])], "20261211", BASE)
        self.assertEqual([r["id"] for r in merged["regions"]], ["luxembourg", "provence", "grand-est"])
        self.assertEqual(merged["regions"][:2], published["regions"])
        self.assertEqual(merged["world"], published["world"])
        self.assertEqual(merged["build"], "20261211")

    def test_the_new_region_points_to_the_new_release(self):
        new = send.merge(catalogue(), [entry("grand-est", url="https://example.org/maps")], "20261211", BASE)["regions"][0]
        self.assertEqual(new["url"], f"{BASE}/grand-est.pmtiles")
        self.assertEqual(new["names"]["url"], f"{BASE}/grand-est.names")
        self.assertEqual(new["relief"]["url"], f"{BASE}/grand-est.relief.pmtiles")

    def test_a_region_already_there_is_replaced_at_its_place(self):
        published = catalogue(entry("normandie"), entry("provence"))
        merged = send.merge(published, [entry("normandie", ["france"], size=9)], "20261101", BASE)
        self.assertEqual([r["id"] for r in merged["regions"]], ["normandie", "provence"])
        self.assertEqual((merged["regions"][0]["bytes"], merged["regions"][0]["group"]), (9, ["france"]))
        self.assertEqual(merged["build"], "20261201")  # the newest of the two

    def test_the_place_in_the_tree_is_kept_as_written(self):
        north = entry("nouvelle-aquitaine-nord", ["france", "nouvelle-aquitaine"])
        merged = send.merge(catalogue(entry("lux", ["benelux"])), [north], "20261211", BASE)
        self.assertEqual([r.get("group") for r in merged["regions"]], [["benelux"], ["france", "nouvelle-aquitaine"]])


class Refusals(unittest.TestCase):
    def folder(self, checks="OK", size=None, drop=None):
        data = tempfile.TemporaryDirectory()
        self.addCleanup(data.cleanup)
        out = os.path.join(data.name, "corse")
        os.makedirs(out)
        region = entry("corse", ["france"])
        for part in [region, region["names"], region["relief"]]:
            with open(os.path.join(out, part["file"]), "wb") as f:
                f.write(b"abc")
            part["sha256"] = hashlib.sha256(b"abc").hexdigest()
        if size:
            region["bytes"] = size
        with open(os.path.join(out, "catalogue.json"), "w", encoding="utf-8") as f:
            json.dump(catalogue(region), f)
        if checks is not None:
            with open(os.path.join(out, "checks-corse.txt"), "w", encoding="utf-8") as f:
                f.write(checks + "\n")
        if drop:
            os.remove(os.path.join(out, drop))
        return data.name

    def refused(self, data, rid="corse"):
        with self.assertRaises(send.Refused) as caught:
            send.load(data, rid)
        return str(caught.exception)

    def test_a_whole_region_is_taken(self):
        self.assertEqual(send.load(self.folder(), "corse")[0]["id"], "corse")

    def test_a_failed_check(self):
        self.assertIn("check", self.refused(self.folder(checks="FAILED: check.py contours")))

    def test_no_checks_file(self):
        self.assertIn("checks-corse.txt", self.refused(self.folder(checks=None)))

    def test_a_missing_file(self):
        self.assertIn("corse.names", self.refused(self.folder(drop="corse.names")))

    def test_a_file_that_is_not_the_one_the_catalogue_describes(self):
        self.assertIn("corse.pmtiles", self.refused(self.folder(size=4)))

    def test_a_file_over_the_limit_of_a_release(self):
        with unittest.mock.patch.object(send, "LIMIT", 2):
            self.assertIn("2 GB", self.refused(self.folder()))

    def test_a_region_never_built(self):
        self.assertIn("nowhere", self.refused(self.folder(), "nowhere"))


class Groups(unittest.TestCase):
    LISTED = [{"id": "luxembourg", "group": ["benelux"]}, {"id": "metz-luxembourg", "group": ["test"]}]

    def test_only_the_groups_of_listed_regions_change(self):
        published = catalogue(entry("luxembourg"), entry("metz-luxembourg", ["france"]), entry("gone", ["france"]))
        moved = send.regroup(published, self.LISTED)
        self.assertEqual([r.get("group") for r in moved["regions"]], [["benelux"], ["test"], ["france"]])
        for before, after in zip(published["regions"], moved["regions"]):
            self.assertEqual({**before, "group": 0}, {**after, "group": 0})
        self.assertEqual({**moved, "regions": []}, {**published, "regions": []})

    def run_groups(self, published, *flags):
        calls, uploaded = [], {}

        def gh(*args):
            calls.append(args[:2])
            if args[:2] == ("release", "view"):
                return json.dumps({"tagName": "maps-old", "url": "https://maps.test/releases/tag/maps-old"})
            if args[:2] == ("release", "download"):
                return json.dumps(published)
            if args[:2] == ("release", "upload"):
                with open(args[3], encoding="utf-8") as f:
                    uploaded[os.path.basename(args[3])] = json.load(f)
            return ""

        with mock.patch.object(send, "gh", gh), mock.patch.object(send, "write_table"), mock.patch("builtins.print"):
            send.main(["--groups", *flags])
        return calls, uploaded

    def test_a_dry_run_only_reads(self):
        calls, _ = self.run_groups(catalogue(entry("metz-luxembourg")))
        self.assertEqual(calls, [("release", "view"), ("release", "download")])

    def test_an_upload_sends_the_catalogue_and_nothing_else(self):
        calls, uploaded = self.run_groups(catalogue(entry("metz-luxembourg")), "--upload")
        self.assertEqual(list(uploaded), ["catalogue.json"])
        self.assertEqual(uploaded["catalogue.json"]["regions"][0]["group"], ["test"])
        self.assertEqual(calls[2:], [("release", "create"), ("release", "upload"), ("release", "edit")])

    def test_nothing_to_move_makes_no_release(self):
        with self.assertRaises(SystemExit):
            self.run_groups(catalogue(entry("metz-luxembourg", ["test"])), "--upload")


class Table(unittest.TestCase):
    URL = "https://maps.test/releases/download/maps-20261210-1055"

    def published(self):
        return catalogue(entry("provence", url=self.URL, size=2_000_000),
                         entry("grand-est", ["france"], url=self.URL, size=100_000_000),
                         entry("corse", ["france", "nouvelle-aquitaine"], url=BASE))

    def test_one_line_a_region_with_its_place_size_and_date(self):
        text = send.table(self.published(), ["Corse"], ["Bretagne"])
        # map, names and relief: three parts of 100 MB each
        self.assertIn("| Grand-Est | France | 300 MB | 2026-12-10 |", text)
        self.assertIn("| Provence | (top of the list) | 6 MB | 2026-12-10 |", text)
        self.assertIn("| Corse | France / Nouvelle-Aquitaine | 0 MB |  |", text)  # no date in that address
        self.assertIn("**Built, not sent yet:** Corse.", text)
        self.assertIn("**Still to build:** Bretagne.", text)

    def test_the_same_catalogue_gives_the_same_table(self):
        turned = self.published()
        turned["regions"].reverse()
        self.assertEqual(send.table(self.published(), [], []), send.table(turned, [], []))

    def test_only_the_part_between_the_marks_of_the_readme_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "README.md")
            with open(path, "wb") as f:
                f.write(f"before\r\n{send.BEGIN}\r\nold\r\n{send.END}\r\nafter\r\n".encode())
            send.write_table(path, "new\nlines\n")
            with open(path, "rb") as f:
                got = f.read()
        self.assertEqual(got, f"before\r\n{send.BEGIN}\r\nnew\r\nlines\r\n{send.END}\r\nafter\r\n".encode())

    def test_what_is_built_and_what_is_left_come_from_the_workshop_folder(self):
        data = Refusals.folder(self)
        trial = [{"id": "corse", "name": "Corse"}, {"id": "bretagne", "name": "Bretagne"}]
        self.assertEqual(send.local_state(data, catalogue(), trial), (["Corse"], ["Bretagne"]))
        sent = send.load(data, "corse")[0]
        self.assertEqual(send.local_state(data, catalogue(sent), trial), ([], ["Bretagne"]))


if __name__ == "__main__":
    unittest.main()
