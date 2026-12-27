#!/usr/bin/env python3
"""Step 2 (runs on the owner's Windows PC): fetch captions for the newest queue file and upload them.

  python fetch_transcripts.py [--profile NAME] [--dry-run]

Needs: Python 3.9+, `pip install youtube-transcript-api`, the AWS CLI, and an AWS profile that can read
queue/ and write transcripts/ under s3://kk-aidev-cdk-203644095638-us-east-1/ai-dev-poc/blog/ .
YouTube blocks cloud IPs, which is why this runs at home. Uses the same call as yt-transcripts:
YouTubeTranscriptApi().fetch(video_id), text joined with spaces.

Uploads <videoId>.txt on success, or <videoId>.failed.txt (error class name) so the write step can see the failure.
Videos that already have a .txt are skipped, so it is safe to run daily.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def fetch_text(video_id):
    from youtube_transcript_api import YouTubeTranscriptApi
    t = YouTubeTranscriptApi().fetch(video_id)
    return " ".join(s.text.replace("\n", " ") for s in t)


def run(profile, fetch=fetch_text, dry_run=False, log=print):
    names = common.s3_list(common.s3_uri("queue"), profile)
    newest = common.newest_queue_name(names)
    if not newest:
        log("no queue file yet")
        return 0
    queue = json.loads(common.s3_get(common.s3_uri("queue", newest), profile))
    done = failed = 0
    for topic in queue.get("topics", []):
        for v in topic.get("videos", []):
            vid = v["id"]
            if not common.VIDEO_ID.match(vid):
                log("skip bad id")
                continue
            target = common.s3_uri("transcripts", vid + ".txt")
            if common.s3_exists(target, profile):
                continue
            try:
                text = fetch(vid)
                if len(text.split()) < 50:
                    raise ValueError("TooShort")
            except Exception as e:  # keep going; report the class only
                log("failed %s: %s" % (vid, type(e).__name__))
                failed += 1
                if not dry_run:
                    common.s3_put(common.s3_uri("transcripts", vid + ".failed.txt"), type(e).__name__.encode(), profile)
                continue
            log("ok %s (%d words)" % (vid, len(text.split())))
            done += 1
            if not dry_run:
                common.s3_put(target, text.encode("utf-8"), profile)
    log("uploaded %d, failed %d (queue %s)" % (done, failed, newest))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=os.environ.get("AWS_PROFILE"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    return run(a.profile, dry_run=a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
