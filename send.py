"""Sends regions built on the workshop PC to a GitHub release, where the app reads them.

Run from Windows, in this repository, with the `gh` signed in there (never from WSL). Without --upload
it only prints what it would do: nothing is created, changed or sent.

Usage: python send.py [--upload] [--data H:/OSTIE-data/out] REGION_ID...
       python send.py --groups [--upload]   moves published regions to the groups the region files give now
       python send.py --table      only rewrites the README's table from the catalogue published now

The app reads `catalogue.json` of the latest release. An upload makes a new release holding the files of
the regions sent and a catalogue that is the published one plus them, or with them in place of the same
ids. The other regions keep their addresses in the releases that already hold them, so nothing is
uploaded twice and no published file is ever overwritten. The release is a draft until every file is
in it, the catalogue last: the app sees all of it or nothing. Nothing is ever deleted.

With --groups the new release holds the catalogue alone: the published one, with the "group" of each
region taken from regions.json (or regions-trial.json). Every file stays where it is.

After an upload (and with --table) the table of what the phone can download is rewritten in README.md.
It stays a local change: commit it on a branch and open a pull request.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

LIMIT = 2_000_000_000  # GitHub takes files under 2 GiB in a release
PARTS = ("names", "relief", "contours")
TITLE = "Maps from the workshop"  # publish.yml refuses to run over a latest release named so
HERE = os.path.dirname(os.path.abspath(__file__))
BEGIN = "<!-- downloads: written by send.py, do not edit by hand -->"
END = "<!-- downloads: end -->"


class Refused(Exception):
    pass


def parts(region):
    """The file descriptions of a catalogue entry: the map itself, then names, relief and contours."""
    return [region] + [region[key] for key in PARTS if key in region]


def checked(data, rid):
    """The catalogue entry of a region built in data/rid with its checks passed, and its build date."""
    folder = os.path.join(data, rid)
    try:
        with open(os.path.join(folder, "catalogue.json"), encoding="utf-8") as f:
            built = json.load(f)
        region = next(r for r in built["regions"] if r["id"] == rid)
    except (OSError, StopIteration):
        raise Refused(f"{rid}: no built region in {folder}") from None
    checks = os.path.join(folder, f"checks-{rid}.txt")
    if not os.path.isfile(checks):
        raise Refused(f"{rid}: no checks-{rid}.txt, its checks are not known to have passed")
    with open(checks, encoding="utf-8", errors="replace") as f:
        # check_schema.py may say FAILED for a kind a small region lacks; build-region.sh does not block on it.
        if any(line.startswith(("FAILED: verify", "FAILED: check.py")) for line in f):
            raise Refused(f"{rid}: a check failed, see {checks}")
    return region, built["build"]


def load(data, rid):
    """As `checked`, and every file is there, under 2 GB and the one the catalogue describes."""
    region, build = checked(data, rid)
    folder = os.path.join(data, rid)
    for part in parts(region):
        path = os.path.join(folder, part["file"])
        if not os.path.isfile(path):
            raise Refused(f"{rid}: {part['file']} is missing")
        size = os.path.getsize(path)
        if size >= LIMIT:
            raise Refused(f"{rid}: {part['file']} is {size / 1e9:.2f} GB, over the 2 GB a release file may weigh")
        if size != part["bytes"] or sha256(path) != part["sha256"]:
            raise Refused(f"{rid}: {part['file']} is not the file its catalogue describes")
    return region, build


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def merge(published, regions, build, base_url):
    """`published` with `regions` added, or put where the same id was; their files are under `base_url`."""
    out = json.loads(json.dumps(published))
    for region in json.loads(json.dumps(regions)):
        for part in parts(region):
            part["url"] = f"{base_url}/{part['file']}"
        ids = [r["id"] for r in out["regions"]]
        if region["id"] in ids:
            out["regions"][ids.index(region["id"])] = region
        else:
            out["regions"].append(region)
    out["build"] = max(out["build"], build)
    return out


def regroup(published, listed):
    """`published` with the place in the app's tree that `listed` (entries of the region files) gives each region."""
    groups = {r["id"]: r["group"] for r in listed if "group" in r}
    out = json.loads(json.dumps(published))
    for region in out["regions"]:
        if region["id"] in groups:
            region["group"] = groups[region["id"]]
    return out


def table(published, waiting, to_build):
    """The README's part: what the published catalogue offers, then the names of what is not there yet."""
    lines = [f"**What the phone can download today** (catalogue of {len(published['regions'])} regions):", "",
             "| Region | In the app's tree | To download | Published |", "| --- | --- | --- | --- |"]  # fmt: skip
    for region in sorted(published["regions"], key=lambda r: (r.get("group", []), r["name"])):
        place = " / ".join(g.title() for g in region.get("group", [])) or "(top of the list)"
        size = sum(part["bytes"] for part in parts(region)) / 1e6
        day = re.search(r"/download/maps-(\d{4})(\d\d)(\d\d)-", region["url"])
        lines.append(f"| {region['name']} | {place} | {size:.0f} MB | {'-'.join(day.groups()) if day else ''} |")
    if waiting:
        lines += ["", f"**Built, not sent yet:** {', '.join(waiting)}."]
    if to_build:
        lines += ["", f"**Still to build:** {', '.join(to_build)}."]
    return "\n".join(lines) + "\n"


def local_state(data, published, trial):
    """Names of the workshop's regions built but not published as built, and of those not built."""
    have = {r["id"]: r["sha256"] for r in published["regions"]}
    waiting, to_build = [], []
    for region in trial:
        try:
            built = checked(data, region["id"])[0]
        except Refused:
            to_build.append(region["name"])
            continue
        if have.get(region["id"]) != built["sha256"]:
            waiting.append(region["name"])
    return waiting, to_build


def write_table(path, text):
    with open(path, "rb") as f:
        readme = f.read().decode("utf-8")
    eol = "\r\n" if "\r\n" in readme else "\n"
    head, rest = readme.split(BEGIN)
    tail = rest.split(END)[1]
    with open(path, "wb") as f:
        f.write(f"{head}{BEGIN}{eol}{text.replace(chr(10), eol)}{END}{tail}".encode("utf-8"))


def gh(*args):
    try:
        return subprocess.run(["gh", *args], check=True, capture_output=True, encoding="utf-8").stdout
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"gh {' '.join(args[:3])} failed, nothing more is done:\n{error.stderr}") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sends regions built on the PC to a GitHub release.")
    parser.add_argument("regions", nargs="*")
    parser.add_argument("--data", default="H:/OSTIE-data/out")
    parser.add_argument("--upload", action="store_true", help="really create the release; without it, only print")
    parser.add_argument("--table", action="store_true", help="only rewrite the README's table; sends nothing")
    parser.add_argument("--groups", action="store_true", help="republish only the catalogue, with today's groups")
    args = parser.parse_args(argv)
    if bool(args.regions) + args.table + args.groups != 1:
        parser.error("give region ids, or --table or --groups alone")
    with open(os.path.join(HERE, "regions-trial.json"), encoding="utf-8") as f:
        trial = json.load(f)["regions"]
    readme = os.path.join(HERE, "README.md")

    loaded, refused = [], []
    for rid in args.regions:
        try:
            loaded.append(load(args.data, rid))
        except Refused as error:
            refused.append(str(error))
    if refused:
        raise SystemExit("Nothing sent:\n" + "\n".join(refused))

    # The release the app reads now, and the address releases have: both asked to GitHub, none written here.
    latest = json.loads(gh("release", "view", "--json", "tagName,url"))
    published = json.loads(gh("release", "download", latest["tagName"], "--pattern", "catalogue.json", "--output", "-"))
    if args.table:
        write_table(readme, table(published, *local_state(args.data, published, trial)))
        print(f"README.md rewritten from the catalogue of {latest['tagName']}. Commit it on a branch.")
        return
    tag = f"maps-{datetime.datetime.now(datetime.timezone.utc):%Y%m%d-%H%M}"
    base_url = latest["url"].replace(f"/releases/tag/{latest['tagName']}", f"/releases/download/{tag}")
    if args.groups:
        with open(os.path.join(HERE, "regions.json"), encoding="utf-8") as f:
            merged = regroup(published, trial + json.load(f)["regions"])
        if merged == published:
            raise SystemExit("Nothing to move: the published groups are already those of the region files.")
    else:
        merged = merge(published, [region for region, _ in loaded], max(build for _, build in loaded), base_url)
    files = [os.path.join(args.data, region["id"], part["file"]) for region, _ in loaded for part in parts(region)]

    print(f"Published now: {latest['tagName']}. New release: {tag}")
    for path in files:
        print(f"  upload {os.path.getsize(path) / 1e6:9.1f} MB  {path}")
    print(f"  upload catalogue.json, last. {sum(map(os.path.getsize, files)) / 1e9:.2f} GB in all")
    had = {r["id"]: r for r in published["regions"]}
    for region in merged["regions"]:
        if region["id"] in {r["id"] for r, _ in loaded}:
            what = "replaced" if region["id"] in had else "added"
        else:
            what = "kept" if region == had[region["id"]] else "moved"
        print(f"  {what:8} {region['id']:32} {'/'.join(region.get('group', [])) or '(top of the list)'}")
    text = json.dumps(merged, ensure_ascii=False, indent=2) + "\n"
    downloads = table(merged, *local_state(args.data, merged, trial))
    if not args.upload:
        print("\nCatalogue that would be published:\n" + text)
        print("Table that would go in README.md:\n\n" + downloads)
        print("Dry run: nothing was created or sent. Add --upload to do it.")
        return

    gh("release", "create", tag, "--draft", "--title", f"{TITLE} {merged['build']}", "--notes",
       ("Only the catalogue: regions moved in the app's list." if args.groups
        else f"Built on the workshop PC: {', '.join(args.regions)}.")
       + " © IGN (BD TOPO®, RGE ALTI®), Licence Ouverte 2.0; © OpenStreetMap contributors, ODbL.")  # fmt: skip
    for path in files:
        print(f"uploading {path}", flush=True)
        gh("release", "upload", tag, path)
    with tempfile.TemporaryDirectory() as folder:
        catalogue = os.path.join(folder, "catalogue.json")
        with open(catalogue, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        gh("release", "upload", tag, catalogue)
    gh("release", "edit", tag, "--draft=false", "--latest")
    write_table(readme, downloads)
    print(f"Published: {tag}. README.md rewritten: commit it on a branch.")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    main()
