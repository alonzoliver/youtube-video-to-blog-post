"""Shared helpers: slugs, word normalising, and a thin wrapper over the aws CLI.

No third-party packages. Python 3.9 compatible.
"""
import json
import os
import re
import subprocess

BUCKET = "kk-aidev-cdk-203644095638-us-east-1"
PREFIX = "ai-dev-poc/blog"
REGION = "us-east-1"
PLACEHOLDER_TAG = "AMAZON_TAG_PENDING"
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def words(text):
    """Lower-case word list with punctuation removed, for overlap checks."""
    return re.findall(r"[a-z0-9']+", text.lower().replace("\u2019", "'"))


def s3_uri(*parts):
    return "s3://%s/%s/%s" % (BUCKET, PREFIX, "/".join(parts))


def aws(args, profile, input_bytes=None):
    """Run `aws <args>` and return stdout bytes. Raises RuntimeError with stderr."""
    cmd = ["aws"] + list(args) + ["--region", REGION]
    if profile:
        cmd += ["--profile", profile]
    p = subprocess.run(cmd, input=input_bytes, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise RuntimeError("aws %s failed: %s" % (" ".join(args[:3]), p.stderr.decode("utf-8", "replace").strip()))
    return p.stdout


def s3_list(prefix_uri, profile):
    """Return object names (last path part) directly under prefix_uri."""
    out = aws(["s3", "ls", prefix_uri.rstrip("/") + "/"], profile).decode()
    return [line.split()[-1] for line in out.splitlines() if line.strip() and not line.strip().startswith("PRE")]


def s3_get(uri, profile):
    return aws(["s3", "cp", uri, "-"], profile)


def s3_put(uri, data, profile):
    aws(["s3", "cp", "-", uri], profile, input_bytes=data)


def s3_exists(uri, profile):
    bucket_key = uri[len("s3://"):]
    bucket, key = bucket_key.split("/", 1)
    out = aws(["s3api", "list-objects-v2", "--bucket", bucket, "--prefix", key, "--max-keys", "1",
               "--query", "length(Contents[?Key=='%s'])" % key, "--output", "text"], profile)
    return out.decode().strip() not in ("", "0", "None")


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def newest_queue_name(names):
    q = sorted(n for n in names if re.match(r"^\d{4}-\d{2}-\d{2}\.json$", n))
    return q[-1] if q else None


def repo_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
