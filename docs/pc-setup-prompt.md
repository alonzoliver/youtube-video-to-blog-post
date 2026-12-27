# Prompt for the owner's local Kiro (Windows PC): install the daily transcript task

Paste everything inside the box into Kiro on the PC.

```
Set up a daily Windows scheduled task that fetches YouTube transcripts for my blog pipeline. Show me the output of each step. Do not print or save any secret. Stop and tell me if a step fails.

1. Install tools if missing: Python 3.9+ (python --version), then: pip install youtube-transcript-api. The AWS CLI must be installed (aws --version).

2. Get the code: git clone https://github.com/alonzoliver/youtube-video-to-blog-post.git C:\yt-blog   (if it exists: git -C C:\yt-blog pull).

3. Find an AWS profile that can use the transcript bucket. Run, for each profile in "aws configure list-profiles":
   aws s3 ls s3://kk-aidev-cdk-203644095638-us-east-1/ai-dev-poc/blog/queue/ --profile <name> --region us-east-1
   The profile must list that prefix (the account is 203644095638). If none works, STOP and tell me: I need to give you an AWS access for that account that can read blog/queue/ and write blog/transcripts/. Do not use any other bucket.

4. Test without uploading (use the working profile name):
   python C:\yt-blog\scripts\fetch_transcripts.py --profile <name> --dry-run
   It should print "ok <id>" lines or "no queue file yet". Show me the output.

5. Create the daily task at 07:00 (replace <name>):
   schtasks /Create /TN "YT Blog Transcripts" /SC DAILY /ST 07:00 /TR "cmd /c python C:\yt-blog\scripts\fetch_transcripts.py --profile <name> >> C:\yt-blog\fetch.log 2>&1" /F
   Then run it once now: schtasks /Run /TN "YT Blog Transcripts", wait 60 seconds and show me the last 20 lines of C:\yt-blog\fetch.log.

6. Tell me the task name, the profile used, and the last log lines. If the PC is asleep at 07:00 the task should still run when it wakes: in Task Scheduler open the task, Settings, and tick "Run task as soon as possible after a scheduled start is missed".
```

Notes for the owner: the script only reads the newest queue file, skips videos already uploaded, and uploads `<videoId>.txt` (or `<videoId>.failed.txt` when YouTube refuses). It never deletes anything.
