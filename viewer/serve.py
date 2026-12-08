#!/usr/bin/env python3
"""Serves the map viewer and a folder of map files on this computer only, then prints the address.

Usage: viewer/serve.py [FOLDER_WITH_MAP_FILES] [--port 8765]

The page is at /, the files of the folder at /maps/. A PMTiles file is read piece by piece
("range" requests), which Python's own http.server does not answer: that is all this adds.
Nothing is fetched from the internet: run `npm ci` once in viewer/ for the two libraries.
"""
import argparse
import http.server
import json
import os
import re
import sys

VIEWER = os.path.dirname(os.path.abspath(__file__))


class Handler(http.server.SimpleHTTPRequestHandler):
    maps = "."

    def translate_path(self, path):
        clean = path.split("?", 1)[0].split("#", 1)[0]
        if clean.startswith("/maps/"):
            # basename: only files directly in the folder, never a path out of it
            return os.path.join(self.maps, os.path.basename(clean))
        self.directory = VIEWER
        return super().translate_path(path)

    def send_head(self):
        if self.path.split("?", 1)[0] == "/maps/":
            names = sorted(n for n in os.listdir(self.maps) if n.endswith(".pmtiles"))
            return self.answer(200, json.dumps(names).encode(), "application/json")
        match = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        path = self.translate_path(self.path)
        if not match or not os.path.isfile(path):
            return super().send_head()
        size = os.path.getsize(path)
        start = int(match.group(1))
        end = min(int(match.group(2) or size - 1), size - 1)
        if start > end:
            self.send_error(416)
            return None
        handle = open(path, "rb")
        handle.seek(start)
        self.range_left = end - start + 1
        self.send_response(206)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(self.range_left))
        self.end_headers()
        return handle

    def answer(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        return None

    def copyfile(self, source, output):
        left = getattr(self, "range_left", None)
        if left is None:
            return super().copyfile(source, output)
        while left > 0:
            chunk = source.read(min(left, 1 << 16))
            if not chunk:
                break
            output.write(chunk)
            left -= len(chunk)
        self.range_left = None

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("maps", nargs="?", default=".", help="folder with the .pmtiles files (default: here)")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not os.path.isdir(os.path.join(VIEWER, "node_modules", "maplibre-gl")):
        sys.exit("The viewer's libraries are missing: run `npm ci` once in the viewer folder.")
    Handler.maps = os.path.abspath(args.maps)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    base = f"http://127.0.0.1:{args.port}/"
    names = sorted(n for n in os.listdir(Handler.maps) if n.endswith(".pmtiles"))
    print(f"Map viewer: {base}", flush=True)
    for name in names:
        if ".relief." not in name and ".contours." not in name and name != "world.pmtiles":
            print(f"  {base}?map={name}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
