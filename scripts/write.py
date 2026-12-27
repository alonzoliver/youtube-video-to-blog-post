#!/usr/bin/env python3
"""Step 3 (runs on the Kiro host): prepare writing inputs, then validate and place finished drafts.

  python3 scripts/write.py prepare --posts-dir <linkedidea>/infrastructure/poc-site-src/blogs/sections/video-notes/posts [--work DIR]
  python3 scripts/write.py finish <slug> --posts-dir <posts dir> --site-out <linkedidea>/infrastructure/poc-sites/blogs --hub-config <linkedidea>/infrastructure/poc-site-src/blogs/config.json [--work DIR]

prepare: for each queued topic with no post yet and ALL transcripts uploaded, download the transcripts to
<work>/<slug>/transcripts/ and write <work>/<slug>/prompt.md from prompts/write_post.md. It prints one line per
topic: READY, WAITING (some transcripts missing) or FAILED (a transcript could not be fetched).
The AI (a Kiro cron job) then writes <work>/<slug>/post.json following the prompt.
finish: runs the validator on post.json, copies it into the posts dir, rebuilds the whole site. No git here.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "site"))
import build  # noqa: E402
import common  # noqa: E402
import validate_post  # noqa: E402

PROFILE = "kiro-pipeline"
TEMPLATE = os.path.join(HERE, "..", "prompts", "write_post.md")


def default_work():
    return os.path.join(os.environ.get("KIROCREW_SCRATCH", "."), "blog-work")


def render_prompt(template, topic, date, tdir):
    vids = "\n".join("- id %s | %s | channel: %s | published %s | transcript file: %s" % (
        v["id"], v["title"], v["channel"], v["published"], os.path.join(tdir, v["id"] + ".txt")) for v in topic["videos"])
    return (template.replace("{{PHRASE}}", topic["phrase"]).replace("{{SLUG}}", topic["slug"])
            .replace("{{DATE}}", date).replace("{{VIDEOS}}", vids))


def classify(topic, have, failed):
    """have/failed: sets of video ids with .txt / .failed.txt. Returns READY, WAITING or FAILED."""
    ids = [v["id"] for v in topic["videos"]]
    missing = [i for i in ids if i not in have]
    if not missing:
        return "READY"
    return "FAILED" if any(i in failed for i in missing) else "WAITING"


def prepare(posts_dir, work, s3get, s3list, today, log=print):
    with open(TEMPLATE, encoding="utf-8") as f:
        template = f.read()
    names = s3list(common.s3_uri("transcripts"))
    have = {n[:-4] for n in names if re.match(r"^[A-Za-z0-9_-]{11}\.txt$", n)}
    failed = {n[:-11] for n in names if n.endswith(".failed.txt")}
    ready = []
    for qn in sorted(n for n in s3list(common.s3_uri("queue")) if re.match(r"^\d{4}-\d{2}-\d{2}\.json$", n)):
        q = json.loads(s3get(common.s3_uri("queue", qn)))
        for topic in q.get("topics", []):
            slug = topic["slug"]
            if os.path.exists(os.path.join(posts_dir, slug + ".json")):
                continue
            state = classify(topic, have, failed)
            log("%s %s" % (state, slug))
            if state != "READY":
                continue
            tdir = os.path.join(work, slug, "transcripts")
            os.makedirs(tdir, exist_ok=True)
            for v in topic["videos"]:
                with open(os.path.join(tdir, v["id"] + ".txt"), "wb") as f:
                    f.write(s3get(common.s3_uri("transcripts", v["id"] + ".txt")))
            with open(os.path.join(work, slug, "inputs.json"), "w", encoding="utf-8") as f:
                json.dump(topic, f, indent=2)
            with open(os.path.join(work, slug, "prompt.md"), "w", encoding="utf-8") as f:
                f.write(render_prompt(template, topic, today.isoformat(), tdir))
            ready.append(slug)
    return ready


def finish(slug, posts_dir, site_out, work, config_path, hub_config, log=print, rebuild_hub=True):
    post_path = os.path.join(work, slug, "post.json")
    with open(post_path, encoding="utf-8") as f:
        post = json.load(f)
    cfg = build.load_config(config_path, hub_config)
    if post.get("slug") != slug:
        log("REJECT: post slug does not match %s" % slug)
        return 1
    ids = [v.get("id", "") for v in post.get("videos", []) if isinstance(v, dict)]
    errs = validate_post.validate(post, validate_post.load_transcripts(os.path.join(work, slug, "transcripts"), ids), cfg)
    if errs:
        for e in errs:
            log("REJECT: " + e)
        return 1
    os.makedirs(posts_dir, exist_ok=True)
    shutil.copyfile(post_path, os.path.join(posts_dir, slug + ".json"))
    build.build(cfg, build.load_posts(posts_dir), site_out)
    if rebuild_hub:  # the hub build writes sitemap.xml and the home page
        hub_build = os.path.join(os.path.dirname(os.path.abspath(hub_config)), "build.py")
        subprocess.run([sys.executable, hub_build, "--out", site_out, "--config", hub_config], check=True)
    log("OK: %s placed in %s and hub rebuilt in %s" % (slug, posts_dir, site_out))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--posts-dir", required=True)
    p.add_argument("--work", default=default_work())
    f = sub.add_parser("finish")
    f.add_argument("slug")
    f.add_argument("--posts-dir", required=True)
    f.add_argument("--site-out", required=True)
    f.add_argument("--work", default=default_work())
    f.add_argument("--config", default=os.path.join(HERE, "..", "site", "config.json"))
    f.add_argument("--hub-config", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "prepare":
        prepare(a.posts_dir, a.work, lambda u: common.s3_get(u, PROFILE), lambda u: common.s3_list(u, PROFILE), datetime.date.today())
        return 0
    return finish(a.slug, a.posts_dir, a.site_out, a.work, a.config, a.hub_config)


if __name__ == "__main__":
    sys.exit(main())
