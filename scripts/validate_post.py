#!/usr/bin/env python3
"""Reject a draft post that breaks the rules.

  python3 scripts/validate_post.py <post.json> <transcripts dir holding <videoId>.txt> --hub-config <hub config.json> [--config site/config.json]

Checks: schema, one phrase in title/slug, 2-5 videos with transcripts, rendered page carries the Amazon and
FTC disclosures near the top and in the footer, every product is named in the transcript of the video it cites,
no raw links or prices in post text, no run of more than 40 words copied from any transcript.
Exit 0 = ok, 1 = errors printed one per line.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "site"))
import build  # noqa: E402
from common import SLUG, VIDEO_ID, slugify, words  # noqa: E402

MAX_COPIED_WORDS = 40
MIN_WORDS = 300
DISCLOSURE_WINDOW = 1500  # characters of <main> in which the disclosure must appear


def post_strings(p):
    out = [p.get("title", ""), p.get("summary", ""), p.get("description", "")] + list(p.get("takeaways", []))
    for s in p.get("sections", []):
        out.append(s.get("heading", ""))
        out += s.get("paragraphs", [])
    for v in p.get("videos", []):
        out.append(v.get("summary", ""))
    for pr in p.get("products", []):
        out.append(pr.get("context", ""))
    return [x for x in out if isinstance(x, str)]


def longest_copied_run(post_words, transcript_words, limit):
    """True if post_words shares a run of more than `limit` consecutive words with transcript_words."""
    n = limit + 1
    if len(post_words) < n or len(transcript_words) < n:
        return False
    grams = {tuple(transcript_words[i:i + n]) for i in range(len(transcript_words) - n + 1)}
    return any(tuple(post_words[i:i + n]) in grams for i in range(len(post_words) - n + 1))


def validate(post, transcripts, cfg):
    errs = []
    for k in ("slug", "phrase", "title", "description", "date", "summary", "takeaways", "sections", "videos", "products"):
        if k not in post:
            errs.append("missing field: %s" % k)
    if errs:
        return errs
    if not SLUG.match(post["slug"]):
        errs.append("slug is not lowercase-hyphen")
    phrase = post["phrase"].strip().lower()
    if post["slug"] != slugify(phrase):
        errs.append("slug must equal the slugified phrase (%s)" % slugify(phrase))
    if phrase not in post["title"].lower():
        errs.append("title must contain the phrase")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", post["date"]):
        errs.append("date must be YYYY-MM-DD")
    if not 50 <= len(post["description"]) <= 170:
        errs.append("description must be 50-170 characters")
    if not post["takeaways"] or not post["sections"]:
        errs.append("needs takeaways and sections")
    vids = post["videos"]
    if not 2 <= len(vids) <= 5:
        errs.append("post must cover 2 to 5 videos")
    by_id = {}
    for v in vids:
        vid = v.get("id", "")
        if not VIDEO_ID.match(vid):
            errs.append("bad video id: %r" % vid)
            continue
        by_id[vid] = v
        for k in ("title", "channel", "summary"):
            if not v.get(k):
                errs.append("video %s missing %s" % (vid, k))
        if vid not in transcripts:
            errs.append("no transcript for video %s" % vid)
    strings = post_strings(post)
    text = " ".join(strings)
    if len(words(text)) < MIN_WORDS:
        errs.append("post has fewer than %d words" % MIN_WORDS)
    if re.search(r"https?://|www\.|<[a-z/]", text, re.I):
        errs.append("post text must not contain links or HTML; links are built by the site")
    for pr in post["products"]:
        pid = pr.get("video_id")
        name = pr.get("name", "")
        if pid not in by_id:
            errs.append("product %r cites a video that is not in the post" % name)
            continue
        if not name or not pr.get("context"):
            errs.append("product needs name and context")
            continue
        if pid in transcripts and " ".join(words(name)) not in " ".join(words(transcripts[pid])):
            errs.append("product %r is not named in the transcript of %s" % (name, pid))
        if re.search(r"[$€£]\s?\d|\d\s?(stars?|/5)|\bstar rating\b|\brated\b", pr.get("context", "") + name, re.I):
            errs.append("product %r has a price or rating; do not state either" % name)
    pw = words(text)
    for vid, t in transcripts.items():
        if vid in by_id and longest_copied_run(pw, words(t), MAX_COPIED_WORDS):
            errs.append("more than %d words in a row copied from transcript %s" % (MAX_COPIED_WORDS, vid))
    if errs:
        return errs
    # Rendered-page disclosure checks.
    page = build.render_post(cfg, post)
    main = page.split("<main", 1)[1]
    head = main[:DISCLOSURE_WINDOW]
    want = build.amazon_disclosure(cfg)
    if want not in head:
        errs.append("Amazon disclosure missing near top of post")
    if build.FTC_SHORT not in head:
        errs.append("FTC disclosure missing near top of post")
    foot = page.split("<footer", 1)[1]
    if want not in foot or build.FTC_TEXT not in foot:
        errs.append("footer is missing Amazon or FTC disclosure")
    return errs


def load_transcripts(tdir, ids):
    out = {}
    for i in ids:
        path = os.path.join(tdir, i + ".txt")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                out[i] = f.read()
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("post")
    ap.add_argument("transcripts")
    ap.add_argument("--config", default=os.path.join(HERE, "..", "site", "config.json"))
    ap.add_argument("--hub-config", required=True)
    a = ap.parse_args(argv)
    with open(a.post, encoding="utf-8") as f:
        post = json.load(f)
    cfg = build.load_config(a.config, a.hub_config)
    ids = [v.get("id", "") for v in post.get("videos", []) if isinstance(v, dict)]
    errs = validate(post, load_transcripts(a.transcripts, ids), cfg)
    for e in errs:
        print("REJECT: " + e)
    if not errs:
        print("OK")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
