"""BASE_ONLY=1 build-region.sh: only the base map is replaced, once the checks pass, and the rest stays byte for byte.

Runs the real build-region.sh next to a stub build.sh and stub checks, in a temporary home and data folder.
Needs Linux with jq and GNU time (the workshop PC's WSL, the CI runners): skipped elsewhere.
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NEEDED = os.name == "posix" and shutil.which("jq") and os.path.exists("/usr/bin/time")


def tree(folder):
    """Every file under folder -> its checksum."""
    found = {}
    for root, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(root, name)
            with open(path, "rb") as f:
                found[os.path.relpath(path, folder)] = hashlib.sha256(f.read()).hexdigest()
    return found


def sha(data):
    return hashlib.sha256(data).hexdigest()


@unittest.skipUnless(NEEDED, "needs Linux, jq and GNU time")
class BaseOnly(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        maps, self.home, self.data = (os.path.join(self.root, d) for d in ("maps", "home", "data"))
        os.makedirs(maps)
        os.makedirs(os.path.join(self.home, "venv", "bin"))
        with open(os.path.join(HERE, "build-region.sh"), encoding="utf-8", newline="") as f:
            self.script = os.path.join(maps, "build-region.sh")
            self.write(self.script, f.read().replace("\r\n", "\n"))
        os.chmod(self.script, 0o755)
        # The stubs: build.sh writes a "new" base map naming the BD TOPO edition it was asked for.
        self.write(os.path.join(maps, "build.sh"), '#!/bin/sh\n[ -z "$STUB_BUILD_FAILS" ] || exit 1\n'
                   'echo "new $BDTOPO_EDITION date=$3 base_only=$BASE_ONLY" > "$1/r1.pmtiles"\necho tools-new > "$1/TOOLS"\n', 0o755)
        self.write(os.path.join(maps, "check.py"), "")
        self.write(os.path.join(maps, "check_schema.py"), "import os, sys\nprint('OK')\nsys.exit(1 if os.environ.get('STUB_SCHEMA_FAILS') else 0)\n")
        self.write(os.path.join(self.home, "venv", "bin", "pmtiles"), '#!/bin/sh\n[ -z "$STUB_VERIFY_FAILS" ]\n', 0o755)
        self.write(os.path.join(maps, "regions.json"), json.dumps({"regions": [{"id": "r1"}]}))
        self.out = os.path.join(self.data, "out", "r1")
        os.makedirs(self.out)
        for name, data in {"r1.pmtiles": b"old", "r1.names": b"names", "r1.relief.pmtiles": b"relief", "r1.contours.pmtiles": b"lines",
                           "world.pmtiles": b"world", "BUILD": b"20261213\n", "TOOLS": b"tools", "checks-r1.txt": b"checks"}.items():
            self.write(os.path.join(self.out, name), data)
        part = lambda name, data: {"file": name, "bytes": len(data), "sha256": sha(data)}  # noqa: E731
        self.write(os.path.join(self.out, "catalogue.json"), json.dumps({"build": "20261213", "regions": [
            {"id": "r1", **part("r1.pmtiles", b"old"), "attribution": "© IGN, BD TOPO® 2026-09-15, Licence Ouverte 2.0",
             "names": part("r1.names", b"names"), "relief": part("r1.relief.pmtiles", b"relief"),
             "contours": part("r1.contours.pmtiles", b"lines")}]}))

    def write(self, path, data, mode=None):
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode())
        if mode:
            os.chmod(path, mode)

    def run_script(self, **env):
        return subprocess.run([self.script, "r1"], cwd=self.root, capture_output=True, text=True, timeout=120, env={
            **os.environ, "OSTIE_HOME": self.home, "OSTIE_DATA": self.data, "KEEP_MIN": "0", "BASE_ONLY": "1", **env})

    def test_only_the_base_map_changes(self):
        before = tree(self.out)
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        after = tree(self.out)
        with open(os.path.join(self.out, "r1.pmtiles"), "rb") as f:
            new = f.read()
        self.assertIn(b"new 2026-09-15 date=20261213 base_only=1", new)  # the catalogue's edition and Protomaps date
        for name in ("r1.names", "r1.relief.pmtiles", "r1.contours.pmtiles", "world.pmtiles", "BUILD", "TOOLS"):
            self.assertEqual(after[name], before[name], name)
        with open(os.path.join(self.out, "catalogue.json"), encoding="utf-8") as f:
            catalogue = json.load(f)["regions"][0]
        self.assertEqual((catalogue["bytes"], catalogue["sha256"]), (len(new), sha(new)))
        self.assertEqual(catalogue["names"]["sha256"], sha(b"names"))
        # The old map and the old catalogue are kept, aside.
        self.assertEqual(tree(os.path.join(self.data, "out", "_before-base-only", "r1"))["r1.pmtiles"], before["r1.pmtiles"])
        self.assertIn("catalogue.json", tree(os.path.join(self.data, "out", "_before-base-only", "r1")))

    def test_a_failed_check_or_build_leaves_the_region_as_it_was(self):
        before = tree(self.out)
        for env in ({"STUB_VERIFY_FAILS": "1"}, {"STUB_BUILD_FAILS": "1"}, {"STUB_SCHEMA_FAILS": "1"}):
            result = self.run_script(**env)
            self.assertNotEqual(result.returncode, 0, env)
            self.assertEqual(tree(self.out), before, env)
            self.assertFalse(os.path.exists(os.path.join(self.data, "out", "_before-base-only")), env)

    def test_a_region_not_built_yet_is_refused(self):
        os.remove(os.path.join(self.out, "catalogue.json"))
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("r1.pmtiles.new", os.listdir(self.out))


if __name__ == "__main__":
    unittest.main()
