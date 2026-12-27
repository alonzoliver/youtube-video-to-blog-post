# Kiro cron prompts (host)

## Step 1: find (no LLM, command job)
Command: `cd ~/workplace/youtube-video-to-blog-post && git pull --ff-only && python3 scripts/find.py`

## Step 3: write (agent job). Use this text as the cron message

```
Blog write step for youtube-video-to-blog-post. Follow docs/OPERATIONS.md. Never print secrets. Local checks are the gate.

1. Update the tool repo: if ~/workplace/youtube-video-to-blog-post is missing run `gh repo clone alonzoliver/youtube-video-to-blog-post ~/workplace/youtube-video-to-blog-post`; then `git -C ~/workplace/youtube-video-to-blog-post pull --ff-only`. Run aws-check (~/bin/aws-check).
2. Make a fresh clone of linkedidea: `gh repo clone alonzoliver/linkedidea $KIROCREW_SCRATCH/yvb-li` (remove an old $KIROCREW_SCRATCH/yvb-li first only if it is yours and clean). Never edit ~/workplace/linkedidea.
3. In the tool repo run:
   python3 scripts/write.py prepare --posts-dir $KIROCREW_SCRATCH/yvb-li/infrastructure/poc-site-src/blogs/sections/video-notes/posts --work $KIROCREW_SCRATCH/blog-work
   If no line says READY, stop and reply "no work" (mention any FAILED lines).
4. For each READY slug: read $KIROCREW_SCRATCH/blog-work/<slug>/prompt.md and all its transcripts, write $KIROCREW_SCRATCH/blog-work/<slug>/post.json exactly as the prompt says, then run:
   python3 scripts/write.py finish <slug> --posts-dir $KIROCREW_SCRATCH/yvb-li/infrastructure/poc-site-src/blogs/sections/video-notes/posts --site-out $KIROCREW_SCRATCH/yvb-li/infrastructure/poc-sites/blogs --hub-config $KIROCREW_SCRATCH/yvb-li/infrastructure/poc-site-src/blogs/config.json --work $KIROCREW_SCRATCH/blog-work
   Fix REJECT lines (max 3 rounds). If still rejected, skip that slug and report the REJECT lines.
5. In $KIROCREW_SCRATCH/yvb-li: `git checkout -b kiro/blog-<slug>` (a literal name), `bash scripts/pipeline/check.sh` must be green (run `npm ci` first if node_modules is missing, PATH=~/workplace/.node/bin:$PATH). `git add infrastructure/poc-sites/blogs infrastructure/poc-site-src/blogs` (only these paths), commit, push to the literal branch name (`git push origin HEAD:refs/heads/kiro/blog-<slug>`, never from a variable), `gh pr create`, `gh pr merge --squash --delete-branch`.
   Between slugs: `git checkout main && git pull --ff-only` in the linkedidea clone, then re-run step 3.
6. Do not deploy; the pipeline deploys merged main. Reply in 3 lines: slugs written, PR URLs, REJECT/FAILED notes.
```
