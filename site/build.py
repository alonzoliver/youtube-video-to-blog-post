#!/usr/bin/env python3
"""Render the Video Notes section of the blogs hub (blogs.linkedidea.com) from post JSON files.

  python3 site/build.py --posts <dir of *.json> --out <hub site dir> --hub-config <hub config.json> [--config site/config.json]

Reads <hub dir>/assets/img/credits.json for hero images. Writes only <out>/video-notes/: index.html, <post-slug>/index.html per post and posts.json (a manifest the hub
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


# The helpers below (picture .. page) mirror the hub build.py in alonzoliver/linkedidea so both generators share one look and
# one stylesheet (/assets/style.css, owned by the hub). Change them together.
def picture(cid, entry, sizes, eager=False):
    """Responsive <picture>: WebP with a JPEG fallback at 600 and 1200 px wide. Width/height are set to avoid layout shift."""
    base = "/assets/img/" + cid
    load = 'fetchpriority="high"' if eager else 'loading="lazy"'
    return ('<picture><source type="image/webp" srcset="%(b)s-600.webp 600w, %(b)s-1200.webp 1200w" sizes="%(s)s">'
            '<img src="%(b)s-1200.jpg" srcset="%(b)s-600.jpg 600w, %(b)s-1200.jpg 1200w" sizes="%(s)s" alt="%(a)s" width="%(w)d" height="%(h)d" %(l)s decoding="async"></picture>') % {
        "b": base, "s": sizes, "a": esc(entry["alt"]), "w": entry["width"], "h": entry["height"], "l": load}


def caption(entry):
    if entry["kind"] == "illustration":
        return "Illustration: %s" % esc(entry["author"])
    who = esc(entry["author"]) + (", " + esc(entry["agency"]) if entry["agency"] else "")
    return 'Photo: %s. %s, via <a href="%s" rel="noopener">Wikimedia Commons</a>.' % (who, esc(entry["license"]), esc(entry["source_url"]))


def figure(cid, credits, eager=True):
    e = credits[cid]
    return '<figure class="heroimg">%s<figcaption>%s</figcaption></figure>' % (picture(cid, e, "(min-width:760px) 704px, 100vw", eager), caption(e))


def add_toc(body):
    """Give each <h2> an id and put an 'On this page' list before the first one when there are 4 or more."""
    heads, used = [], set()

    def tag(m):
        text = re.sub(r"<[^>]+>", "", m.group(1))
        sid = re.sub(r"[^a-z0-9]+", "-", html.unescape(text).lower()).strip("-") or "section"
        while sid in used:
            sid += "-2"
        used.add(sid)
        heads.append((sid, text))
        return '<h2 id="%s">%s</h2>' % (sid, m.group(1))

    body = re.sub(r"<h2>(.*?)</h2>", tag, body, flags=re.S)
    if len(heads) < 4:
        return body
    toc = '<nav class="toc" aria-label="On this page"><p class="toc-t">On this page</p><ol>%s</ol></nav>' % "".join(
        '<li><a href="#%s">%s</a></li>' % (i, t) for i, t in heads)
    return body.replace('<h2 id="%s">' % heads[0][0], toc + '<h2 id="%s">' % heads[0][0], 1)


def icon(name, cls="ic"):
    return '<img class="%s" src="/assets/icons/%s.svg" alt="" width="24" height="24">' % (cls, esc(name))


def card(credits, path, title, desc, cid, chip_icon, chip):
    return ('<li class="card"><div class="card-img">%s</div><div class="card-b"><p class="chip">%s%s</p>'
            '<h3><a href="%s">%s</a></h3><p>%s</p></div></li>') % (
        picture(cid, credits[cid], "(min-width:760px) 340px, 100vw"), icon(chip_icon), esc(chip), esc(path), esc(title), esc(desc))


def page(cfg, title, description, path, body, crumbs, h1, lead, notice="", noindex=False, disclose=False, og_type="website",
         credits=None, hero=None, kind="page", chip=None, meta=""):
    """crumbs: [(label, path)] after 'Blogs'; the last entry is the current page.
    kind: "article" or "page" (reading column) or "index" (wide). hero: image id shown under the heading and used for og:image.
    chip: (icon name, label) shown above the heading."""
    url = "https://%s%s" % (cfg["host"], path)
    trail = [("Blogs", "/")] + crumbs
    if path == "/":
        trail = [("Blogs", "/")]
    items = []
    for i, (label, p) in enumerate(trail):
        if i == len(trail) - 1:
            items.append('<li aria-current="page">%s</li>' % esc(label))
        else:
            items.append('<li><a href="%s">%s</a></li>' % (esc(p), esc(label)))
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": label, "item": "https://%s%s" % (cfg["host"], p)} for i, (label, p) in enumerate(trail)]}
    nav = "".join('<a href="/%s/">%s%s</a>' % (s["slug"], icon(s["icon"], "ic sm"), esc(s["name"])) for s in cfg["sections"])
    disc = ('<p class="disc"><strong>Disclosure:</strong> %s %s <a href="/affiliate-disclosure/">Details</a></p>' % (esc(amazon_disclosure(cfg)), esc(FTC_SHORT))) if disclose else ""
    note = '<p class="note">%s</p>' % esc(notice) if notice else ""
    robots = '<meta name="robots" content="noindex">' if noindex else ""
    og_id = hero or cfg["hub_cover"]
    og_img = ('<meta property="og:image" content="https://%s/assets/img/%s-1200.jpg"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="800">'
              '<meta property="og:image:alt" content="%s"><meta name="twitter:card" content="summary_large_image">') % (cfg["host"], og_id, esc(credits[og_id]["alt"]))
    wrap = "w" if kind == "index" else "w read"
    chip_html = '<p class="chip">%s%s</p>' % (icon(chip[0]), esc(chip[1])) if chip else ""
    hero_html = figure(hero, credits) if hero else ""
    meta_html = '<p class="meta">%s</p>' % meta if meta else ""
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>%(t)s</title><meta name="description" content="%(d)s"><link rel="canonical" href="%(u)s">%(r)s
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="/assets/apple-touch-icon.png"><meta name="theme-color" content="#0b5fff">
<meta property="og:title" content="%(t)s"><meta property="og:description" content="%(d)s"><meta property="og:type" content="%(og)s"><meta property="og:url" content="%(u)s"><meta property="og:site_name" content="%(n)s">%(ogi)s
<script type="application/ld+json">%(ld)s</script><link rel="stylesheet" href="/assets/style.css"></head><body>
<a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="bar"><a class="brand" href="/"><img src="/assets/favicon.svg" alt="" width="28" height="28">%(n)s</a><input type="checkbox" id="nav-t" class="nav-t"><label for="nav-t" class="nav-btn">Menu</label><nav class="main" aria-label="Sections">%(nav)s<a href="/about/">About</a></nav></div></header>
<div class="%(wrap)s"><nav class="crumbs" aria-label="Breadcrumb"><ol>%(crumbs)s</ol></nav></div>
<div class="hero"><div class="%(wrap)s">%(chip)s<h1>%(h1)s</h1><p class="lead">%(lead)s</p>%(meta)s%(heroimg)s</div></div>
<main class="%(wrap)s" id="main">%(disc)s%(body)s%(note)s</main>
<footer><div class="w"><p>%(amz)s</p><p>%(ftc)s</p><p>%(ai)s</p><p><a href="/affiliate-disclosure/">Affiliate disclosure</a> &middot; <a href="/about/">About</a> &middot; <a href="/contact/">Contact</a> &middot; <a href="/privacy/">Privacy</a> &middot; <a href="/sitemap.xml">Sitemap</a></p><p>%(co)s, %(addr)s. Not affiliated with YouTube or Google.</p></div></footer>
</body></html>
""" % {"t": esc(title), "d": esc(description), "u": esc(url), "r": robots, "og": og_type, "n": esc(cfg["site_name"]), "ogi": og_img,
       "ld": json.dumps(ld).replace("<", "\\u003c"), "nav": nav, "crumbs": "".join(items), "h1": esc(h1), "lead": esc(lead), "wrap": wrap,
       "chip": chip_html, "meta": meta_html, "heroimg": hero_html,
       "disc": disc, "body": body, "note": note, "amz": esc(amazon_disclosure(cfg)), "ftc": esc(FTC_TEXT), "ai": esc(AI_TEXT),
       "co": esc(cfg["company"]), "addr": esc(cfg["address"])}


def order_card(cfg):
    return ('<div class="order" id="order"><h2 style="margin-top:.8em">Want this for your own video?</h2>'
            '<p>Send a YouTube link at checkout. You get a blog post, show notes and chapters by email within 24 hours. '
            '%s per video. Send only videos you own or have permission to use.</p>'
            '<p><a class="btn" href="%s">Order now for %s</a></p></div>') % (esc(cfg["order_price"]), esc(cfg["order_url"]), esc(cfg["order_price"]))


def section(cfg):
    return next(x for x in cfg["sections"] if x["slug"] == SECTION)


def hero_id(cfg, p=None):
    """A post may name a credited hub image in "hero"; otherwise the section cover illustration is used."""
    cid = (p or {}).get("hero") or section(cfg)["cover"]
    if cid not in cfg["credits"]:
        raise ValueError("hero image %s is not in the hub credits.json" % cid)
    return cid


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
    o = []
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
        o.append('<p class="note">Only products named in the videos above. Links go to Amazon search results. %s</p><ul class="products">' % esc(amazon_disclosure(cfg)))
        for pr in p["products"]:
            v = by_id[pr["video_id"]]
            o.append('<li><a href="%s" rel="sponsored nofollow noopener" target="_blank">%s</a><p>%s</p><p class="meta">Mentioned in %s</p></li>' % (
                esc(amazon_url(pr.get("search") or pr["name"], tag)), esc(pr["name"]), esc(pr["context"]), esc(v["title"])))
        o.append("</ul>")
    else:
        o.append("<p>No products were named in these videos.</p>")
    o.append(order_card(cfg))
    name = cfg["section_name"]
    sec = section(cfg)
    return page(cfg, "%s | %s" % (p["title"], name), p["description"], post_path(p), add_toc("\n".join(o)),
                [(name, "/%s/" % SECTION), (p["title"], post_path(p))], p["title"], p["summary"], og_type="article", disclose=True,
                credits=cfg["credits"], hero=hero_id(cfg, p), kind="article", chip=(sec["icon"], sec["name"]),
                meta="Published <time datetime=\"%s\">%s</time> &middot; summary of %d videos" % (esc(p["date"]), esc(p["date"]), len(p["videos"])))


def render_index(cfg, posts):
    o = [order_card(cfg)]
    o.append("<h2>What you get</h2><ul class=\"tight\"><li>A blog post of 600 to 1,200 words from what was said in the video.</li><li>Show notes and chapters for the video description.</li><li>Three title ideas and a meta description.</li></ul>")
    o.append("<h2>Video notes</h2><p>Each post summarizes several YouTube videos on one topic. They show the kind of post you get.</p>")
    sec = section(cfg)
    if posts:
        o.append('<ul class="grid">%s</ul>' % "".join(card(cfg["credits"], post_path(p), p["title"], p["description"], hero_id(cfg, p), sec["icon"], sec["name"]) for p in posts))
        o.append('<p class="disc">%s Posts may link to Amazon for products named in the videos. <a href="/affiliate-disclosure/">Disclosure</a></p>' % esc(amazon_disclosure(cfg)))
    else:
        o.append("<p>Posts are coming. The first video summaries are being prepared and will appear here. Nothing is published yet.</p>")
    o.append("<h2>Questions</h2><p><strong>Does it work on any video?</strong> It works on videos with captions, including most auto-captioned English videos.</p>"
             "<p><strong>Is it AI?</strong> Yes. An AI drafts the post from the captions and an automated check runs before it is sent.</p>"
             "<p><strong>Refunds?</strong> If it is not useful, reply to the email and you get your %s back. Orders email: <a href=\"mailto:%s\">%s</a>.</p>" % (
                 esc(cfg["order_price"]), esc(cfg["contact_email"]), esc(cfg["contact_email"])))
    return page(cfg, cfg["home_title"], cfg["home_description"], "/%s/" % SECTION, "\n".join(o),
                [(cfg["section_name"], "/%s/" % SECTION)], cfg["home_h1"], cfg["home_lead"],
                credits=cfg["credits"], hero=hero_id(cfg), kind="index", chip=(sec["icon"], sec["name"]))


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
    with open(os.path.join(os.path.dirname(os.path.abspath(hub_path)), "assets", "img", "credits.json"), encoding="utf-8") as f:
        cfg["credits"] = json.load(f)  # image credits live with the hub images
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
