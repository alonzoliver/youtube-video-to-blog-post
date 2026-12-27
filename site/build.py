#!/usr/bin/env python3
"""Render the static blog from post JSON files.

  python3 site/build.py --posts <dir of *.json> --out <site dir> [--config site/config.json]

Output: index.html, <slug>/index.html per post, affiliate-disclosure/, 404.html,
sitemap.xml, robots.txt, llms.txt. Every string from a post is HTML-escaped.
Disclosures are injected here, never by the post author.
"""
import argparse
import datetime
import glob
import html
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from common import PLACEHOLDER_TAG, SLUG, VIDEO_ID  # noqa: E402

AMAZON_SENTENCE = "As an Amazon Associate I earn from qualifying purchases."
NO_TAG_NOTICE = "Amazon links on this page are plain search links. We do not earn from them yet."
FTC_TEXT = ("Affiliate disclosure: links marked sponsored may be affiliate links. If you buy through one we may earn "
            "a commission at no extra cost to you. We only link products that are named in the videos we summarize, "
            "and the commission does not change what we write.")
FTC_SHORT = "Links marked sponsored may be affiliate links; we may earn a commission at no extra cost to you."
AI_TEXT = "These summaries are written by AI from video captions and checked by an automated validator. Watch the source videos for the full story."

CSS = """:root{--ink:#1c2230;--mut:#586074;--acc:#0b5fff;--soft:#f3f6fb;--line:#dde3ee}
*{box-sizing:border-box}body{margin:0;font:17px/1.65 system-ui,-apple-system,Segoe UI,sans-serif;color:var(--ink)}
.w{max-width:760px;margin:0 auto;padding:0 18px}
header.top{border-bottom:1px solid var(--line)}header.top .w{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:center;padding:12px 18px}
header.top a{color:var(--ink);text-decoration:none;font-size:15px}header.top a.brand{font-weight:700;margin-right:auto}
.hero{background:var(--soft);padding:30px 0 22px;border-bottom:1px solid var(--line)}
h1{font-size:clamp(26px,5vw,38px);line-height:1.2;margin:.1em 0 .3em}h2{margin-top:1.7em;line-height:1.3}
.lead{color:var(--mut);font-size:19px;margin:0}a{color:var(--acc)}
.disc{font-size:14px;border-left:4px solid #b45309;background:#fffbeb;padding:6px 12px;margin:16px 0}
.card{background:var(--soft);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:20px 0}
.btn{display:inline-block;background:#c2410c;color:#fff;border-radius:8px;padding:13px 24px;font-weight:700;text-decoration:none}
.video{position:relative;padding-top:56.25%;margin:10px 0;background:#000}.video iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
.note,.meta{font-size:14px;color:var(--mut)}ul.tight li{margin:5px 0}
footer{background:var(--soft);border-top:1px solid var(--line);margin-top:40px;padding:22px 0;font-size:14px;color:var(--mut)}"""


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


def page(cfg, title, description, path, body, jsonld=None, noindex=False):
    host = cfg["host"]
    url = "https://%s%s" % (host, path)
    ld = '<script type="application/ld+json">%s</script>' % json.dumps(jsonld).replace("<", "\\u003c") if jsonld else ""
    robots = '<meta name="robots" content="noindex">' if noindex else ""
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>%(t)s</title><meta name="description" content="%(d)s"><link rel="canonical" href="%(u)s">%(r)s
<meta property="og:title" content="%(t)s"><meta property="og:description" content="%(d)s"><meta property="og:type" content="website"><meta property="og:url" content="%(u)s">
%(ld)s<style>%(css)s</style></head><body>
<header class="top"><div class="w"><a class="brand" href="/">%(n)s</a><a href="/#order">Order a post, %(p)s</a><a href="/affiliate-disclosure/">Disclosure</a></div></header>
%(body)s
<footer><div class="w"><p>%(amz)s</p><p>%(ftc)s</p><p>%(ai)s</p><p>%(n)s is an independent service, not affiliated with YouTube or Google. Questions: <a href="mailto:%(em)s">%(em)s</a>.
<br><a href="/affiliate-disclosure/">Disclosure</a> &middot; <a href="/llms.txt">llms.txt</a> &middot; <a href="/sitemap.xml">Sitemap</a></p></div></footer>
</body></html>
""" % {"t": esc(title), "d": esc(description), "u": esc(url), "r": robots, "ld": ld, "css": CSS, "n": esc(cfg["site_name"]),
       "p": esc(cfg["order_price"]), "body": body, "amz": esc(amazon_disclosure(cfg)),
       "ftc": esc(FTC_TEXT), "ai": esc(AI_TEXT), "em": esc(cfg["support_email"])}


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


def render_post(cfg, p):
    tag = affiliate_tag(cfg)
    by_id = {v["id"]: v for v in p["videos"]}
    o = ['<div class="hero"><div class="w"><p class="meta">Published %s &middot; summary of %d videos</p><h1>%s</h1><p class="lead">%s</p></div></div>' % (
        esc(p["date"]), len(p["videos"]), esc(p["title"]), esc(p["summary"]))]
    o.append('<main class="w"><p class="disc"><strong>Disclosure:</strong> %s %s <a href="/affiliate-disclosure/">Details</a></p>' % (
        esc(amazon_disclosure(cfg)), esc(FTC_SHORT)))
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
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": p["title"], "description": p["description"],
          "datePublished": p["date"], "inLanguage": "en-US", "mainEntityOfPage": "https://%s/%s/" % (cfg["host"], p["slug"])}
    return page(cfg, "%s | %s" % (p["title"], cfg["site_name"]), p["description"], "/%s/" % p["slug"], "\n".join(o), ld)


def render_home(cfg, posts):
    o = ['<div class="hero"><div class="w"><h1>YouTube Video to Blog Post</h1><p class="lead">Send a YouTube link. Get a clean blog post, show notes and chapters you can paste on your site. %s a video.</p></div></div><main class="w">' % esc(cfg["order_price"])]
    o.append(order_card(cfg))
    o.append("<h2>What you get</h2><ul class=\"tight\"><li>A blog post of 600 to 1,200 words from what was said in the video.</li><li>Show notes and chapters for the video description.</li><li>Three title ideas and a meta description.</li></ul>")
    o.append("<h2>Free sample posts</h2><p>Each post below summarizes several YouTube videos on one topic. They show the kind of post you get.</p>")
    if posts:
        o.append('<ul class="tight">%s</ul>' % "".join('<li><a href="/%s/">%s</a> <span class="meta">%s</span></li>' % (esc(p["slug"]), esc(p["title"]), esc(p["date"])) for p in posts))
    else:
        o.append("<p>The first sample posts are being written. Check back soon.</p>")
    o.append('<p class="disc">%s Posts may link to Amazon for products named in the videos. <a href="/affiliate-disclosure/">Disclosure</a></p>' % esc(amazon_disclosure(cfg)))
    o.append("<h2>Questions</h2><p><strong>Does it work on any video?</strong> It works on videos with captions, including most auto-captioned English videos.</p>"
             "<p><strong>Is it AI?</strong> Yes. An AI drafts the post from the captions and an automated check runs before it is sent.</p>"
             "<p><strong>Refunds?</strong> If it is not useful, reply to the email and you get your %s back.</p></main>" % esc(cfg["order_price"]))
    ld = {"@context": "https://schema.org", "@type": "Service", "name": "YouTube video to blog post", "description": cfg["home_description"],
          "url": "https://%s/" % cfg["host"], "offers": {"@type": "Offer", "price": "1.99", "priceCurrency": "USD", "url": cfg["order_url"]}}
    return page(cfg, cfg["home_title"], cfg["home_description"], "/", "\n".join(o), ld)


def render_disclosure(cfg):
    body = ('<div class="hero"><div class="w"><h1>Affiliate Disclosure</h1></div></div><main class="w">'
            "<p>%s</p><p>%s</p><p>Product links go to Amazon search results. When the Amazon tag is not set, links carry no tag and we earn nothing from them.</p>"
            "<p>%s</p><p>We do not publish fake reviews, star ratings or prices. A product is linked only when it is named in a source video.</p></main>") % (
        esc(amazon_disclosure(cfg)), esc(FTC_TEXT), esc(AI_TEXT))
    return page(cfg, "Affiliate Disclosure | %s" % cfg["site_name"], "How this site earns money from Amazon links and how posts are written.", "/affiliate-disclosure/", body)


def build(cfg, posts, out):
    os.makedirs(out, exist_ok=True)

    def w(rel, text):
        path = os.path.join(out, rel)
        os.makedirs(os.path.dirname(path) or out, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    w("index.html", render_home(cfg, posts))
    w("affiliate-disclosure/index.html", render_disclosure(cfg))
    w("404.html", page(cfg, "Page not found | %s" % cfg["site_name"], "Page not found.", "/404.html",
                       '<main class="w"><h1>Page not found</h1><p><a href="/">Back to the home page</a></p></main>', noindex=True))
    for p in posts:
        w("%s/index.html" % p["slug"], render_post(cfg, p))
    today = max([p["date"] for p in posts] or [datetime.date.today().isoformat()])
    urls = ["/"] + ["/%s/" % p["slug"] for p in posts] + ["/affiliate-disclosure/"]
    w("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">%s</urlset>\n' % "".join(
        "<url><loc>https://%s%s</loc><lastmod>%s</lastmod></url>" % (cfg["host"], u, today) for u in urls))
    w("robots.txt", "User-agent: *\nAllow: /\n\nSitemap: https://%s/sitemap.xml\n" % cfg["host"])
    llms = ["# %s" % cfg["site_name"], "> YouTube video to blog post service, %s per video, plus sample posts that summarize YouTube videos on one topic." % cfg["order_price"], "", "## Pages",
            "- [Home and order](https://%s/)" % cfg["host"]]
    llms += ["- [%s](https://%s/%s/)" % (p["title"], cfg["host"], p["slug"]) for p in posts]
    llms += ["- [Affiliate disclosure](https://%s/affiliate-disclosure/)" % cfg["host"], "", "## Facts",
             "- Posts are AI-written summaries of public YouTube videos. Some product links are Amazon affiliate links."]
    w("llms.txt", "\n".join(llms) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--posts", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--config", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json"))
    a = ap.parse_args(argv)
    with open(a.config, encoding="utf-8") as f:
        cfg = json.load(f)
    build(cfg, load_posts(a.posts), a.out)
    print("built %s" % a.out)


if __name__ == "__main__":
    main()
