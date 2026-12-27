#!/usr/bin/env bash
# Local gate: unit tests, then a smoke build of the section from no posts.
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -W ignore -m unittest discover -s tests
tmp=$(mktemp -d)
mkdir "$tmp/posts"
python3 site/build.py --posts "$tmp/posts" --out "$tmp/out" --hub-config tests/hub-config.json >/dev/null
test -s "$tmp/out/video-notes/index.html" && test -s "$tmp/out/video-notes/posts.json"
rm -rf "$tmp"
