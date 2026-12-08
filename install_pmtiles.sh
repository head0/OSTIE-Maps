#!/usr/bin/env bash
# Installs the `pmtiles` tool (https://github.com/protomaps/go-pmtiles) at the version the builds
# are made with, for Linux x86-64, and checks the download against its known checksum.
#
# Usage: [sudo] ./install_pmtiles.sh [FOLDER]   (default /usr/local/bin)
set -euo pipefail
VERSION=1.31.0
SHA256=e80bf5716f45b5330bc1e3037e12f254da89fce23c58b611897fe4a413aee635
archive="$(mktemp)"
curl -sSfL -o "$archive" \
  "https://github.com/protomaps/go-pmtiles/releases/download/v$VERSION/go-pmtiles_${VERSION}_Linux_x86_64.tar.gz"
echo "$SHA256  $archive" | sha256sum -c --quiet
tar xzf "$archive" -C "${1:-/usr/local/bin}" pmtiles
rm "$archive"
