#!/usr/bin/env python3
"""Prints two checksums of each built file: of its bytes, and of what it holds.

To compare two builds made with other tools or on another machine, where the bytes can differ
(see "Reproducing a build" in the README). The second checksum is taken after undoing the
compression: the pixels of each relief tile, the uncompressed vector tile, the rows of a names file.
Same content checksum = the app shows and finds the same thing.

Requires `pip install pmtiles pillow`.

Usage: digest.py FILE [FILE ...]   (.pmtiles or .names)
"""
import gzip
import hashlib
import io
import json
import sqlite3
import sys

from PIL import Image
from pmtiles.reader import MmapSource, Reader, all_tiles
from pmtiles.tile import Compression, TileType


def content_of_tiles(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        source = MmapSource(f)
        reader = Reader(source)
        header = reader.header()
        digest.update(json.dumps(reader.metadata(), sort_keys=True).encode())
        for zxy, data in all_tiles(source):
            if header["tile_compression"] == Compression.GZIP:
                data = gzip.decompress(data)
            if header["tile_type"] == TileType.PNG:
                data = Image.open(io.BytesIO(data)).convert("RGB").tobytes()
            digest.update(repr(zxy).encode() + hashlib.sha256(data).digest())
    return digest.hexdigest()


def content_of_names(path):
    digest = hashlib.sha256()
    db = sqlite3.connect(path)
    for table, order in (("meta", "key"), ("place", "id"), ("house", "street, number")):
        for row in db.execute(f"SELECT * FROM {table} ORDER BY {order}"):
            digest.update(repr(row).encode())
    return digest.hexdigest()


if __name__ == "__main__":
    print("| File | SHA-256 of the file | SHA-256 of its content |")
    print("| --- | --- | --- |")
    for path in sys.argv[1:]:
        with open(path, "rb") as f:
            whole = hashlib.sha256(f.read()).hexdigest()
        content = content_of_names(path) if path.endswith(".names") else content_of_tiles(path)
        print(f"| `{path.split('/')[-1]}` | `{whole}` | `{content}` |")
