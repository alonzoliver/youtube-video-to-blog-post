#!/usr/bin/env python3
"""Render the Video Notes section of the blogs hub (blogs.linkedidea.com) from post JSON files.

  python3 site/build.py --posts <dir of *.json> --out <hub site dir> --hub-config <hub config.json> [--config site/config.json]

Writes only <out>/video-notes/: index.html, <post-slug>/index.html per post and posts.json (a manifest the hub
build reads for its sitemap and home page). The hub (alonzoliver/linkedidea infrastructure/poc-site-src/blogs)
owns the home page, about, contact, privacy, disclosure, sitemap.xml, robots.txt and /assets/style.css.
The one Amazon tag lives in the hub config. Every string from a post is HTML-escaped.
Disclosures are injected here, never by the post author.
"""
import argparse
import glob
import html
import json
import os
import re
import shutil
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from common import PLACEHOLDER_TAG, SLUG, VIDEO_ID  # noqa: E402

SECTION = "video-notes"
AMAZON_SENTENCE = "As an Amazon Associate I earn from qualifying purchases."
NO_TAG_NOTICE = "Amazon links on this page are plain search links. We do not earn from them yet."
FTC_TEXT = ("Affiliate disclosure: links marked sponsored may be affiliate links. If you buy through one we may earn "
            "a commission at no extra cost to you. The commission does not change what we write.")
FTC_SHORT = "Links marked sponsored may be affiliate links; we may earn a commission at no extra cost to you."
AI_TEXT = "These summaries are written by AI from video captions and checked by an automated validator. Watch the source videos for the full story."


def esc(s):
    return html.escape(str(s), quote=True)


def affiliate_tag(cfg):
    tag = (cfg.get("amazon_tag") or "").strip()
    if not tag or tag == PLACEHOLDER_TAG:
        return ""
    if not re.match(r"^[A-Za-z0-9_-]{3,40}$", tag):
        raise ValueError("amazon_tag has invalid characters")
    return tag


def amazon_url(query, tag):
    url = "https://www.amazon.com/s?k=" + urllib.parse.quote_plus(query)
    return url + "&tag=" + urllib.parse.quote_plus(tag) if tag else url


def amazon_disclosure(cfg):
    return AMAZON_SENTENCE if affiliate_tag(cfg) else NO_TAG_NOTICE


def page(cfg, title, description, path, body, crumbs, h1, lead, og_type="website"):
    """Same chrome as the hub build (header nav, breadcrumb, footer). crumbs: [(label, path)] after 'Blogs'."""
    url = "https://%s%s" % (cfg["host"], path)
    trail = [("Blogs", "/")] + crumbs
    items = ['<li><a href="%s">%s</a></li>' % (esc(p), esc(l)) for l, p in trail[:-1]] + ['<li aria-current="page">%s</li>' % esc(trail[-1][0])]
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": l, "item": "https://%s%s" % (cfg["host"], p)} for i, (l, p) in enumerate(trail)]}
    nav = "".join('<a href="/%s/">%s</a>' % (s["slug"], esc(s["name"])) for s in cfg["sections"])
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>%(t)s</title><meta name="description" content="%(d)s"><link rel="canonical" href="%(u)s">
<meta property="og:title" content="%(t)s"><meta property="og:description" content="%(d)s"><meta property="og:type" content="%(og)s"><meta property="og:url" content="%(u)s"><meta property="og:site_name" content="%(n)s">
<script type="application/ld+json">%(ld)s</script><link rel="stylesheet" href="/assets/style.css"></head><body>
<header class="top"><div class="w"><a class="brand" href="/">%(n)s</a>%(nav)s<a href="/about/">About</a></div></header>
<div class="w"><nav class="crumbs" aria-label="Breadcrumb"><ol>%(crumbs)s</ol></nav></div>
<div class="hero"><div class="w"><h1>%(h1)s</h1><p class="lead">%(lead)s</p></div></div>
%(body)s
<footer><div class="w"><p>%(amz)s</p><p>%(ftc)s</p><p>%(ai)s</p><p><a href="/affiliate-disclosure/">Affiliate disclosure</a> &middot; <a href="/about/">About</a> &middot; <a href="/contact/">Contact</a> &middot; <a href="/privacy/">Privacy</a> &middot; <a href="/sitemap.xml">Sitemap</a></p><p>%(co)s, %(addr)s. Not affiliated with YouTube or Google.</p></div></footer>
</body></html>
""" % {"t": esc(title), "d": esc(description), "u": esc(url), "og": og_type, "n": esc(cfg["site_name"]),
       "ld": json.dumps(ld).replace("<", "\\u003c"), "nav": nav, "crumbs": "".join(items), "h1": esc(h1), "lead": esc(lead),
       "body": body, "amz": esc(amazon_disclosure(cfg)), "ftc": esc(FTC_TEXT), "ai": esc(AI_TEXT),
       "co": esc(cfg["company"]), "addr": esc(cfg["address"])}


def order_card(cfg):
    return ('<div class="card" id="order"><h2 style="margin-top:0">Want this for your own video?</h2>'
            '<p>Send a YouTube link at checkout. You get a blog post, show notes and chapters by email within 24 hours. '
            '%s per video. Send only videos you own or have permission to use.</p>'
            '<p><a class="btn" href="%s">Order now for %s</a></p></div>') % (esc(cfg["order_price"]), esc(cfg["order_url"]), esc(cfg["order_price"]))


def load_posts(posts_dir):
    posts = []
    for path in sorted(glob.glob(os.path.join(posts_dir, "*.json"))):
        with open(path, encoding="utf-8") as f:
            p = json.load(f)
        if not SLUG.match(p.get("slug", "")):
            raise ValueError("%s: bad slug" % path)
        for v in p.get("videos", []):
            if not VIDEO_ID.match(v.get("id", "")):
                raise ValueError("%s: bad video id" % path)
        posts.append(p)
    posts.sort(key=lambda p: (p["date"], p["slug"]), reverse=True)
    return posts


def post_path(p):
    return "/%s/%s/" % (SECTION, p["slug"])


def render_post(cfg, p):
    tag = affiliate_tag(cfg)
    by_id = {v["id"]: v for v in p["videos"]}
    o = ['<main class="w"><p class="disc"><strong>Disclosure:</strong> %s %s <a href="/affiliate-disclosure/">Details</a></p>' % (
        esc(amazon_disclosure(cfg)), esc(FTC_SHORT))]
    o.append('<p class="meta">Published %s &middot; summary of %d videos</p>' % (esc(p["date"]), len(p["videos"])))
    o.append("<h2>Key takeaways</h2><ul class=\"tight\">%s</ul>" % "".join("<li>%s</li>" % esc(t) for t in p["takeaways"]))
    for s in p["sections"]:
        o.append("<h2>%s</h2>%s" % (esc(s["heading"]), "".join("<p>%s</p>" % esc(x) for x in s["paragraphs"])))
    o.append("<h2>Source videos</h2>")
    for v in p["videos"]:
        o.append('<h3>%s</h3><p class="meta">Channel: %s &middot; <a href="https://www.youtube.com/watch?v=%s" rel="noopener">Watch on YouTube</a></p>'
                 '<div class="video"><iframe src="https://www.youtube-nocookie.com/embed/%s" title="%s" loading="lazy" allowfullscreen></iframe></div><p>%s</p>' % (
                     esc(v["title"]), esc(v["channel"]), esc(v["id"]), esc(v["id"]), esc(v["title"]), esc(v["summary"])))
    o.append("<h2>Products mentioned</h2>")
    if p["products"]:
        o.append('<p class="note">Only products named in the videos above. Links go to Amazon search results. %s</p><ul class="tight">' % esc(amazon_disclosure(cfg)))
        for pr in p["products"]:
            v = by_id[pr["video_id"]]
            o.append('<li><a href="%s" rel="sponsored nofollow noopener" target="_blank">%s</a>: %s <span class="meta">(mentioned in %s)</span></li>' % (
                esc(amazon_url(pr.get("search") or pr["name"], tag)), esc(pr["name"]), esc(pr["context"]), esc(v["title"])))
        o.append("</ul>")
    else:
        o.append("<p>No products were named in these videos.</p>")
    o.append(order_card(cfg))
    o.append("</main>")
    name = cfg["section_name"]
    return page(cfg, "%s | %s" % (p["title"], name), p["description"], post_path(p), "\n".join(o),
                [(name, "/%s/" % SECTION), (p["title"], post_path(p))], p["title"], p["summary"], og_type="article")


def render_index(cfg, posts):
    o = ['<main class="w">']
    o.append(order_card(cfg))
    o.append("<h2>What you get</h2><ul class=\"tight\"><li>A blog post of 600 to 1,200 words from what was said in the video.</li><li>Show notes and chapters for the video description.</li><li>Three title ideas and a meta description.</li></ul>")
    o.append("<h2>Video notes</h2><p>Each post summarizes several YouTube videos on one topic. They show the kind of post you get.</p>")
    if posts:
        o.append('<ul class="tight">%s</ul>' % "".join('<li><a href="%s">%s</a> <span class="meta">%s</span></li>' % (
            esc(post_path(p)), esc(p["title"]), esc(p["date"])) for p in posts))
        o.append('<p class="disc">%s Posts may link to Amazon for products named in the videos. <a href="/affiliate-disclosure/">Disclosure</a></p>' % esc(amazon_disclosure(cfg)))
    else:
        o.append("<p>Posts are coming. The first video summaries are being prepared and will appear here. Nothing is published yet.</p>")
    o.append("<h2>Questions</h2><p><strong>Does it work on any video?</strong> It works on videos with captions, including most auto-captioned English videos.</p>"
             "<p><strong>Is it AI?</strong> Yes. An AI drafts the post from the captions and an automated check runs before it is sent.</p>"
             "<p><strong>Refunds?</strong> If it is not useful, reply to the email and you get your %s back. Orders email: <a href=\"mailto:%s\">%s</a>.</p></main>" % (
                 esc(cfg["order_price"]), esc(cfg["contact_email"]), esc(cfg["contact_email"])))
    return page(cfg, cfg["home_title"], cfg["home_description"], "/%s/" % SECTION, "\n".join(o),
                [(cfg["section_name"], "/%s/" % SECTION)], cfg["home_h1"], cfg["home_lead"])


def build(cfg, posts, out):
    """Write only <out>/video-notes/. The hub owns everything else."""
    sec = os.path.join(out, SECTION)
    if os.path.isdir(sec):
        shutil.rmtree(sec)

    def w(rel, text):
        path = os.path.join(sec, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    w("index.html", render_index(cfg, posts))
    for p in posts:
        w("%s/index.html" % p["slug"], render_post(cfg, p))
    w("posts.json", json.dumps([{"slug": p["slug"], "path": post_path(p), "title": p["title"], "date": p["date"]} for p in posts], indent=1) + "\n")


def load_config(section_path, hub_path):
    """Section config on top of the hub config. The Amazon tag comes from the hub config only."""
    with open(hub_path, encoding="utf-8") as f:
        cfg = json.load(f)
    with open(section_path, encoding="utf-8") as f:
        sec = json.load(f)
    if "amazon_tag" in sec:
        raise ValueError("amazon_tag belongs in the hub config only")
    cfg.update(sec)
    return cfg


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--posts", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--hub-config", required=True)
    ap.add_argument("--config", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json"))
    a = ap.parse_args(argv)
    build(load_config(a.config, a.hub_config), load_posts(a.posts), a.out)
    print("built %s/%s" % (a.out, SECTION))


if __name__ == "__main__":
    main()
