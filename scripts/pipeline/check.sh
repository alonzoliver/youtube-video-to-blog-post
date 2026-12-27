#!/usr/bin/env bash
# Local gate: unit tests, then a smoke build of the site from no posts.
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -W ignore -m unittest discover -s tests
tmp=$(mktemp -d)
mkdir "$tmp/posts"
python3 site/build.py --posts "$tmp/posts" --out "$tmp/out" >/dev/null
test -s "$tmp/out/index.html" && test -s "$tmp/out/sitemap.xml"
rm -rf "$tmp"
