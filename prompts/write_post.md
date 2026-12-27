# Task: write one blog post as JSON

Topic phrase (the ONE search phrase for this post): {{PHRASE}}
Slug (must equal this exactly): {{SLUG}}
Date: {{DATE}}

Source videos and their transcript files (read each file in full):
{{VIDEOS}}

Write `post.json` next to this prompt (same folder as prompt.md). Output only that file.

## What to write
A summary of the ideas in these videos on the topic, in your own words, for a reader who wants the useful points without watching all of them.
- 600 to 1,000 words in total across summary, takeaways and sections.
- Compare the videos: where they agree, where they differ, what a beginner should do first.
- Credit the channel by name when you attribute an idea ("Channel X suggests ...").
- Quote at most a short phrase (under 15 words) and only with quotation marks. Never copy sentences. The validator rejects any run of more than 40 words copied from a transcript.
- Plain text only. No HTML, no links, no markdown in any field.
- No prices, ratings, star counts, "best" rankings you cannot support, fake reviews or testimonials. Do not say you tested anything.
- Do not invent facts. If a video does not say it, leave it out.

## Products
List a product ONLY if its name is spoken in a transcript (the validator checks the exact name appears in that video's transcript).
For each: `name` (as spoken, brand and model if given), `video_id` (the video that names it), `context` (one sentence on how the video talks about it, no price, no rating), and optional `search` (the Amazon search words, defaults to name).
If no product is named, use an empty list. Do not add products from your own knowledge.

## JSON shape
```json
{
  "slug": "{{SLUG}}",
  "phrase": "{{PHRASE}}",
  "title": "A headline that contains the phrase exactly",
  "description": "Meta description, 50 to 170 characters.",
  "date": "{{DATE}}",
  "summary": "Two or three sentences that open the post.",
  "takeaways": ["4 to 6 short points"],
  "sections": [{"heading": "Section heading", "paragraphs": ["paragraph", "paragraph"]}],
  "videos": [{"id": "<11 char id>", "title": "exact video title", "channel": "channel name", "summary": "2 to 3 sentences on this video"}],
  "products": [{"name": "", "video_id": "", "context": "", "search": ""}]
}
```
Include every source video listed above, with the exact title and channel from the list. Do not add Amazon disclosures or order buttons: the site adds them.

## After writing
Run: `python3 scripts/write.py finish {{SLUG}} --posts-dir <posts dir> --site-out <site dir>`. If it prints REJECT lines, fix post.json and run it again (max 3 rounds). If it still fails, stop and report the REJECT lines.
