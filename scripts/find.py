#!/usr/bin/env python3
"""Step 1 (runs on the Kiro host): find videos for new topics and write a queue file to S3.

  python3 scripts/find.py [--topics topics.json] [--dry-run] [--date YYYY-MM-DD]

Reads the YouTube Data API key from SSM /linkedidea-prod/youtube/api-key (profile kiro-prod-deploy) into memory.
Never prints the key. Quota: search.list = 100 units, videos.list = 1 unit, so 101 units per new topic
(daily default quota is 10,000). Topics already present in an earlier queue file are skipped, and so are videos.
Writes s3://<bucket>/ai-dev-poc/blog/queue/<date>.json with the kiro-pipeline profile.
"""
import argparse
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

KEY_PARAM = "/linkedidea-prod/youtube/api-key"
KEY_PROFILE = "kiro-prod-deploy"
S3_PROFILE = "kiro-pipeline"
VIDEOS_PER_TOPIC = 3
MIN_VIEWS = 5000
MAX_AGE_DAYS = 365
MIN_SECONDS, MAX_SECONDS = 240, 2400
QUOTA_PER_TOPIC = 101


def parse_duration(iso):
    m = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", iso or "")
    if not m:
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def api_get(path, params, key):
    q = urllib.parse.urlencode(dict(params, key=key))
    try:
        with urllib.request.urlopen("https://www.googleapis.com/youtube/v3/%s?%s" % (path, q), timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:  # do not echo the URL: it carries the key
        raise RuntimeError("YouTube API %s returned HTTP %s" % (path, e.code))
    except urllib.error.URLError as e:
        raise RuntimeError("YouTube API %s unreachable: %s" % (path, type(e.reason).__name__))


STOP = {"best", "with", "your", "from", "that", "this", "ideas", "videos", "what", "have", "for", "the", "and"}


def on_topic(snippet, query):
    """At least half of the query's keywords appear in the title or description."""
    keys = [w for w in common.words(query) if len(w) > 3 and w not in STOP]
    text = (snippet["title"] + " " + snippet.get("description", "")).lower()
    return not keys or sum(k in text for k in keys) * 2 >= len(keys)


def mostly_ascii(text):
    return sum(c.isascii() for c in text) >= 0.9 * max(len(text), 1)


def pick_videos(items, used, n=VIDEOS_PER_TOPIC, min_views=MIN_VIEWS, query=""):
    """items: videos.list items. Prefer captioned, then most viewed, one per channel first."""
    ok = []
    for i in items:
        if i["id"] in used or not mostly_ascii(i["snippet"]["title"]) or not on_topic(i["snippet"], query):
            continue
        views = int(i.get("statistics", {}).get("viewCount", 0))
        secs = parse_duration(i.get("contentDetails", {}).get("duration"))
        lang = (i["snippet"].get("defaultAudioLanguage") or i["snippet"].get("defaultLanguage") or "en")
        if views < min_views or not MIN_SECONDS <= secs <= MAX_SECONDS or not lang.lower().startswith("en"):
            continue
        ok.append({"id": i["id"], "title": i["snippet"]["title"], "channel": i["snippet"]["channelTitle"],
                   "published": i["snippet"]["publishedAt"][:10], "views": views,
                   "url": "https://www.youtube.com/watch?v=" + i["id"],
                   "has_caption": i.get("contentDetails", {}).get("caption") == "true"})
    ok.sort(key=lambda v: (not v["has_caption"], -v["views"]))
    picked, channels = [], set()
    for v in ok:
        if v["channel"] not in channels and len(picked) < n:
            picked.append(v)
            channels.add(v["channel"])
    for v in ok:
        if v not in picked and len(picked) < n:
            picked.append(v)
    return picked


def find_for_topic(topic, used, key, today, get=api_get):
    after = (today - datetime.timedelta(days=MAX_AGE_DAYS)).strftime("%Y-%m-%dT00:00:00Z")
    s = get("search", {"part": "snippet", "q": topic["query"], "type": "video", "maxResults": 25, "videoCaption": "closedCaption",
                       "publishedAfter": after, "videoDuration": "medium", "relevanceLanguage": "en"}, key)
    ids = [i["id"]["videoId"] for i in s.get("items", []) if i.get("id", {}).get("videoId")]
    if not ids:
        return []
    v = get("videos", {"part": "snippet,statistics,contentDetails", "id": ",".join(ids)}, key)
    return pick_videos(v.get("items", []), used, query=topic["query"])


def load_topics(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    topics = []
    for t in data["topics"]:
        phrase = t["phrase"].strip().lower()
        topics.append({"slug": common.slugify(phrase), "phrase": phrase, "query": t.get("query") or phrase})
    return topics


def read_prior(s3get, s3list, qprefix):
    """Return (queued topic slugs, used video ids, today's existing topics by slug) from earlier queue files."""
    slugs, vids = set(), set()
    names = [n for n in s3list(qprefix) if re.match(r"^\d{4}-\d{2}-\d{2}\.json$", n)]
    files = {}
    for n in names:
        q = json.loads(s3get(qprefix + "/" + n))
        files[n] = q
        for t in q.get("topics", []):
            slugs.add(t["slug"])
            vids.update(v["id"] for v in t.get("videos", []))
    return slugs, vids, files


def run(topics, key, today, s3get, s3list, s3put, get=api_get, dry_run=False, log=print):
    qprefix = common.s3_uri("queue")
    slugs, used, files = read_prior(s3get, s3list, qprefix)
    name = today.isoformat() + ".json"
    queue = files.get(name, {"date": today.isoformat(), "topics": []})
    added = 0
    for t in topics:
        if t["slug"] in slugs:
            log("skip topic (already queued): %s" % t["slug"])
            continue
        vids = find_for_topic(t, used, key, today, get)
        if len(vids) < 2:
            log("skip topic (fewer than 2 usable videos): %s" % t["slug"])
            continue
        used.update(v["id"] for v in vids)
        queue["topics"].append(dict(t, videos=vids))
        added += 1
        log("queued %s: %d videos" % (t["slug"], len(vids)))
    if not added:
        log("nothing new to queue")
        return None
    body = json.dumps(queue, indent=2).encode()
    if dry_run:
        log(body.decode())
    else:
        s3put(qprefix + "/" + name, body)
        log("wrote %s/%s (about %d quota units)" % (qprefix, name, added * QUOTA_PER_TOPIC))
    return queue


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--topics", default=os.path.join(common.repo_root(), "topics.json"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--date")
    a = ap.parse_args(argv)
    today = datetime.date.fromisoformat(a.date) if a.date else datetime.date.today()
    key = common.aws(["ssm", "get-parameter", "--name", KEY_PARAM, "--with-decryption", "--query", "Parameter.Value", "--output", "text"],
                     KEY_PROFILE).decode().strip()
    run(load_topics(a.topics), key, today,
        s3get=lambda u: common.s3_get(u, S3_PROFILE), s3list=lambda u: common.s3_list(u, S3_PROFILE),
        s3put=lambda u, d: common.s3_put(u, d, S3_PROFILE), dry_run=a.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
