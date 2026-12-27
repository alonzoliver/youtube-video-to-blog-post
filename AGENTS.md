# youtube-video-to-blog-post

SEO blog + content pipeline for the Video Notes section of blogs.linkedidea.com/video-notes/ (the old host youtube-video-to-blog-post.linkedidea.com redirects there). Posts summarize YouTube videos on one topic, link products named in them (Amazon Associates), and sell the $1.99 "YouTube video to blog post" service.

- `site/build.py --posts DIR --out HUBDIR --hub-config HUB/config.json`: renders only `/video-notes/` (section index, one page per post, `posts.json`) from post JSON. Order link in `site/config.json`. Header, footer, cards and hero images mirror the hub build (`page()` and helpers in site/build.py must stay in sync with the hub build.py); styling is the hub's /assets/style.css, and hero images come from the hub's assets/img/credits.json (a post may set `hero`, otherwise the section cover is used). The Amazon tag, site name, contact and section list live in the hub config, one file for the whole hub (`tests/hub-config.json` is a test copy).
- `scripts/find.py` (host), `scripts/fetch_transcripts.py` (owner's PC), `scripts/write.py` + `scripts/validate_post.py` (host).
- Checks: `bash scripts/pipeline/check.sh` (stdlib only, Python 3.9+).
- The hub (home, about, contact, privacy, disclosure, sitemap, ReadyKit) is built by alonzoliver/linkedidea `infrastructure/poc-site-src/blogs/build.py` into `infrastructure/poc-sites/blogs/`; post sources are in `infrastructure/poc-site-src/blogs/sections/video-notes/posts/`. See docs/OPERATIONS.md.
- Never print or store the YouTube key or any token.
