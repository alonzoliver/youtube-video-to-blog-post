# Operations: blogs.linkedidea.com/video-notes/

Two jobs: sample posts that summarize YouTube videos on one topic (with Amazon Associates links for products named in the videos), and the $1.99 order button for the "YouTube video to blog post" service (Stripe Payment Link in `site/config.json`). Part of the blogs hub; youtube-video-to-blog-post.linkedidea.com redirects to it.

## Where things live
| Thing | Place |
|---|---|
| Site generator, config, pipeline scripts | this repo |
| Deployed static site | alonzoliver/linkedidea `infrastructure/poc-sites/blogs/` (shared dev PocHosting, folder `blogs`; the pipeline deploys it). This repo writes only `video-notes/`; the hub build writes the rest |
| Post sources (JSON) | alonzoliver/linkedidea `infrastructure/poc-site-src/blogs/sections/video-notes/posts/<slug>.json` |
| Queue and transcripts | `s3://kk-aidev-cdk-203644095638-us-east-1/ai-dev-poc/blog/{queue,transcripts}/` |
| Topics | `topics.json` (owner edits; phrase = the one search phrase per post) |

## Schedule
| Step | Where | When | Command |
|---|---|---|---|
| 1 find | Kiro host | daily 06:00 UTC | `python3 scripts/find.py` |
| 2 transcripts | owner's Windows PC | daily 07:00 local | `python scripts\fetch_transcripts.py` (see `docs/pc-setup-prompt.md`) |
| 3 write | Kiro host (agent cron) | daily 16:00 UTC | prompt in `docs/cron-write-prompt.md` |

Step 3 only acts on topics whose transcripts have ALL arrived. A topic with a failed transcript shows `FAILED <slug>`; replace the topic or video by hand. A queue file only covers new topics; each phrase is queued once, so add a new phrase for each new post.

## Costs
Target $0 beyond Kiro credits.
- YouTube Data API: `search.list` = 100 units, `videos.list` = 1 unit, so 101 units per new topic. Default quota is 10,000 units a day: about 99 new topics a day. Runs with nothing new cost 0 units (queued topics are skipped before any API call).
- S3: a few KB of text per video in an existing bucket; no new service. The pipeline role can write but not delete, so old queue and transcript files stay (a stray `queue/_probe.json` exists from the access test; the scripts ignore it).
- Hosting: existing shared PocHosting (S3 + CloudFront). No new paid service.
- Writing: Kiro cron job, Kiro credits, no Bedrock.

## Amazon Associates rules to follow
- Not yet an associate: leave `amazon_tag` as `AMAZON_TAG_PENDING`. The site then renders plain Amazon search links and says so. It does NOT claim "I earn from qualifying purchases".
- After approval, set `amazon_tag` in the hub config (`infrastructure/poc-site-src/blogs/config.json` in alonzoliver/linkedidea, the one tag for every section), run the hub build and rebuild the posts. The site then shows "As an Amazon Associate I earn from qualifying purchases." near the top of every post, above the product list and in the footer, plus the FTC affiliate text.
- Links only on the approved site. No affiliate links in email, PDFs or other offline material (the $1.99 deliveries must not contain them).
- No prices, ratings or reviews copied from Amazon. Link only products named in a source video (the validator enforces this).
- Qualifying sales: Amazon closes an account with fewer than 3 qualifying sales in the first 180 days. Keep the site getting traffic and apply only after it has real posts; re-read Amazon's current Operating Agreement before applying (these rules change).

## Validator (scripts/validate_post.py)
Rejects a post that: lacks the Amazon or FTC disclosure in the rendered page (top and footer), names a product that is not in the cited video's transcript, contains a link, price or rating in product text, copies more than 40 words in a row from any transcript, covers fewer than 2 or more than 5 videos, is under 300 words, or does not carry its phrase in the title and slug.

## Kill date and metric
- Live date: TBD (set when the parent deploys). Kill date: live date + 60 days.
- Metric: Search Console clicks on the post phrases and paid Stripe orders. Keep if there is at least 1 paid order or 100 clicks by the kill date. Kill (remove the section from the hub) if there are 0 impressions by live date + 30 days.
- First-dollar path: one Stripe order of $1.99, or the first qualifying Amazon sale.

## Owner must supply
1. Amazon Associates store ID (tag) once approved.
2. Real topics in `topics.json` (3 placeholders ship).
3. An AWS profile on the PC that can read `queue/` and write `transcripts/` under the prefix above (account 203644095638).
