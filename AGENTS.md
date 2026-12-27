# youtube-video-to-blog-post

SEO blog + content pipeline for youtube-video-to-blog-post.linkedidea.com. Posts summarize YouTube videos on one topic, link products named in them (Amazon Associates), and sell the $1.99 "YouTube video to blog post" service.

- `site/build.py`: renders the static site from post JSON. Config in `site/config.json` (Amazon tag, order link).
- `scripts/find.py` (host), `scripts/fetch_transcripts.py` (owner's PC), `scripts/write.py` + `scripts/validate_post.py` (host).
- Checks: `bash scripts/pipeline/check.sh` (stdlib only, Python 3.9+).
- The deployed site lives in alonzoliver/linkedidea `infrastructure/poc-sites/youtube-video-to-blog-post/`, post sources in `infrastructure/poc-site-src/youtube-video-to-blog-post/posts/`. See docs/OPERATIONS.md.
- Never print or store the YouTube key or any token.
