import copy
import datetime
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "site"))
import build  # noqa: E402
import common  # noqa: E402
import fetch_transcripts  # noqa: E402
import find  # noqa: E402
import validate_post  # noqa: E402
import write  # noqa: E402

HUB = os.path.join(ROOT, "tests", "hub-config.json")  # test copy of the hub config (blogs.linkedidea.com)
CFG = build.load_config(os.path.join(ROOT, "site", "config.json"), HUB)
V1, V2 = "AAAAAAAAAAA", "BBBBBBBBBBB"
T1 = "today we look at the Rode NT USB Mini and why a cardioid pattern helps in a noisy room " * 8
T2 = "my pick is the Samson Q2U because it has both usb and xlr and costs little " * 8


def words_text(n, seed):
    return " ".join("%s%d" % (seed, i) for i in range(n))


def good_post():
    return {
        "slug": "best-budget-microphone-for-youtube", "phrase": "best budget microphone for youtube",
        "title": "Best Budget Microphone for YouTube: What Two Creators Say",
        "description": "A plain summary of two YouTube videos on picking a budget microphone for your channel.",
        "date": "2027-01-05", "summary": "Two creators compare cheap microphones. " + words_text(30, "s"),
        "takeaways": ["Pick a cardioid pattern. " + words_text(10, "t")],
        "sections": [{"heading": "Where they agree", "paragraphs": [words_text(160, "p"), words_text(160, "q")]}],
        "videos": [{"id": V1, "title": "Mic one", "channel": "Chan A", "summary": "About mic one."},
                   {"id": V2, "title": "Mic two", "channel": "Chan B", "summary": "About mic two."}],
        "products": [{"name": "Rode NT USB Mini", "video_id": V1, "context": "Chan A uses it in a noisy room."}],
    }


TR = {V1: T1, V2: T2}


class BuildTests(unittest.TestCase):
    def test_untagged_links_have_no_tag_and_neutral_notice(self):
        html = build.render_post(CFG, good_post())
        self.assertIn("https://www.amazon.com/s?k=Rode+NT+USB+Mini", html)
        self.assertNotIn("tag=", html)
        self.assertNotIn(build.AMAZON_SENTENCE, html)
        self.assertIn(build.NO_TAG_NOTICE, html)

    def test_tagged_links_and_disclosure(self):
        cfg = dict(CFG, amazon_tag="jl-20")
        html = build.render_post(cfg, good_post())
        self.assertIn("&amp;tag=jl-20", html)
        self.assertEqual(html.count(build.AMAZON_SENTENCE), 3)  # top, products note, footer
        self.assertIn("As an Amazon Associate I earn from qualifying purchases", html)

    def test_bad_tag_rejected_and_escaping(self):
        with self.assertRaises(ValueError):
            build.affiliate_tag(dict(CFG, amazon_tag="x&y=<"))
        p = good_post()
        p["title"] = "<script>x</script> best budget microphone for youtube"
        self.assertNotIn("<script>x", build.render_post(CFG, p))

    def test_build_writes_site_files(self):
        with tempfile.TemporaryDirectory() as d:
            posts, out = os.path.join(d, "p"), os.path.join(d, "o")
            os.makedirs(posts)
            json.dump(good_post(), open(os.path.join(posts, "best-budget-microphone-for-youtube.json"), "w"))
            build.build(CFG, build.load_posts(posts), out)
            for f in ("index.html", "posts.json", "best-budget-microphone-for-youtube/index.html"):
                self.assertTrue(os.path.exists(os.path.join(out, "video-notes", f)), f)
            self.assertEqual(os.listdir(out), ["video-notes"])  # the hub owns everything else
            self.assertIn(CFG["order_url"], open(os.path.join(out, "video-notes", "index.html")).read())
            self.assertIn("/video-notes/best-budget-microphone-for-youtube/", open(os.path.join(out, "video-notes", "posts.json")).read())
            page = open(os.path.join(out, "video-notes", "best-budget-microphone-for-youtube", "index.html")).read()
            self.assertIn('<link rel="canonical" href="https://blogs.linkedidea.com/video-notes/best-budget-microphone-for-youtube/">', page)
            self.assertIn('aria-label="Breadcrumb"', page)
            self.assertIn('<link rel="icon" href="/assets/favicon.svg"', page)
            self.assertIn('property="og:image" content="https://blogs.linkedidea.com/assets/img/cover-video-notes-1200.jpg"', page)
            self.assertRegex(page, r'<figure class="heroimg"><picture>.*?alt="[^"]+" width="1200" height="800"')
            self.assertIn('<ul class="products">', page)
            self.assertIn('<nav class="toc"', page)

    def test_empty_index_says_posts_coming_and_has_order_button(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "p"))
            build.build(CFG, build.load_posts(os.path.join(d, "p")), os.path.join(d, "o"))
            h = open(os.path.join(d, "o", "video-notes", "index.html")).read()
            self.assertIn("Posts are coming", h)
            self.assertIn('href="https://buy.stripe.com/14A28j57U7rJ1H08nE8Ra01"', h)

    def test_tag_in_section_config_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.json")
            json.dump({"amazon_tag": "x-20"}, open(p, "w"))
            with self.assertRaises(ValueError):
                build.load_config(p, HUB)


class ValidatorTests(unittest.TestCase):
    def test_good_post_passes_both_modes(self):
        self.assertEqual(validate_post.validate(good_post(), TR, CFG), [])
        self.assertEqual(validate_post.validate(good_post(), TR, dict(CFG, amazon_tag="jl-20")), [])

    def test_unmentioned_product_rejected(self):
        p = good_post()
        p["products"].append({"name": "Shure SM7B", "video_id": V2, "context": "Mentioned."})
        self.assertTrue(any("Shure SM7B" in e for e in validate_post.validate(p, TR, CFG)))

    def test_product_with_price_rejected(self):
        p = good_post()
        p["products"][0]["context"] = "Costs $49 and is rated 5 stars."
        self.assertTrue(any("price or rating" in e for e in validate_post.validate(p, TR, CFG)))

    def test_long_copy_rejected_short_quote_allowed(self):
        long_t = words_text(60, "w")
        p = good_post()
        p["sections"][0]["paragraphs"][0] = " ".join(long_t.split()[:41])
        errs = validate_post.validate(p, dict(TR, **{V1: long_t}), CFG)
        self.assertTrue(any("copied" in e for e in errs))
        p["sections"][0]["paragraphs"][0] = " ".join(long_t.split()[:40]) + " " + words_text(150, "z")
        self.assertFalse(any("copied" in e for e in validate_post.validate(p, dict(TR, **{V1: long_t}), CFG)))

    def test_links_and_missing_transcript_and_phrase_rejected(self):
        p = good_post()
        p["summary"] += " see https://example.com"
        self.assertTrue(any("links" in e for e in validate_post.validate(p, TR, CFG)))
        self.assertTrue(any("no transcript" in e for e in validate_post.validate(good_post(), {V1: T1}, CFG)))
        p = good_post()
        p["title"] = "Something else"
        self.assertTrue(any("title must contain" in e for e in validate_post.validate(p, TR, CFG)))

    def test_missing_disclosure_in_render_is_rejected(self):
        saved = build.FTC_SHORT
        try:
            build.FTC_SHORT = "never rendered"
            orig = build.render_post
            build.render_post = lambda cfg, p: orig(cfg, p).replace("never rendered", "")
            self.assertTrue(any("FTC" in e for e in validate_post.validate(good_post(), TR, CFG)))
        finally:
            build.FTC_SHORT = saved
            build.render_post = orig


def yt_item(vid, views=10000, secs="PT10M", ch="C", caption="true", lang="en"):
    return {"id": vid, "snippet": {"title": "t" + vid, "channelTitle": ch, "publishedAt": "2026-10-01T00:00:00Z", "defaultAudioLanguage": lang},
            "statistics": {"viewCount": str(views)}, "contentDetails": {"duration": secs, "caption": caption}}


class FindTests(unittest.TestCase):
    def test_pick_filters_and_dedupes(self):
        items = [yt_item("v1", 9000, ch="A"), yt_item("v2", 50000, ch="A"), yt_item("v3", 100, ch="B"),
                 yt_item("v4", 7000, "PT1M", ch="C"), yt_item("v5", 8000, ch="B", caption="false"), yt_item("v6", 9000, lang="de"),
                 yt_item("v7", 6000, ch="D")]
        got = [v["id"] for v in find.pick_videos(items, used={"v7"})]
        self.assertEqual(got, ["v2", "v5", "v1"])
        off = yt_item("v8")
        off["snippet"]["title"] = "Totally unrelated cooking"
        self.assertEqual(find.pick_videos([off], set(), query="best budget microphone"), [])  # one per channel first (A, B), then fill

    def test_duration(self):
        self.assertEqual(find.parse_duration("PT1H2M3S"), 3723)

    def test_run_skips_queued_topics_and_used_videos_and_writes(self):
        written = {}
        prior = {"2026-12-01.json": {"date": "2026-12-01", "topics": [{"slug": "old-topic", "videos": [{"id": "old1"}]}]}}

        def s3get(u):
            return json.dumps(prior[u.rsplit("/", 1)[1]]).encode()

        def get(path, params, key):
            self.assertEqual(key, "K")
            if path == "search":
                return {"items": [{"id": {"videoId": i}} for i in ("old1", "n1", "n2", "n3")]}
            return {"items": [yt_item(i, ch=i) for i in params["id"].split(",")]}

        topics = [{"slug": "old-topic", "phrase": "old topic", "query": "q"}, {"slug": "new-topic", "phrase": "new topic", "query": "q"}]
        q = find.run(topics, "K", datetime.date(2027, 1, 2), s3get, lambda u: list(prior), lambda u, d: written.update({u: d}), get=get, log=lambda *_: None)
        self.assertEqual([t["slug"] for t in q["topics"]], ["new-topic"])
        self.assertNotIn("old1", [v["id"] for v in q["topics"][0]["videos"]])
        self.assertEqual(list(written), [common.s3_uri("queue", "2027-01-02.json")])

    def test_load_topics(self):
        t = find.load_topics(os.path.join(ROOT, "topics.json"))
        self.assertEqual(len(t), 3)
        self.assertEqual(t[0]["slug"], "best-budget-microphone-for-youtube")


class WriteTests(unittest.TestCase):
    def test_classify(self):
        topic = {"videos": [{"id": "a"}, {"id": "b"}]}
        self.assertEqual(write.classify(topic, {"a", "b"}, set()), "READY")
        self.assertEqual(write.classify(topic, {"a"}, set()), "WAITING")
        self.assertEqual(write.classify(topic, {"a"}, {"b"}), "FAILED")

    def test_prepare_and_finish(self):
        topic = {"slug": "best-budget-microphone-for-youtube", "phrase": "best budget microphone for youtube",
                 "videos": [{"id": V1, "title": "Mic one", "channel": "Chan A", "published": "2026-10-01"},
                            {"id": V2, "title": "Mic two", "channel": "Chan B", "published": "2026-10-02"}]}
        store = {common.s3_uri("queue", "2027-01-02.json"): json.dumps({"topics": [topic]}).encode(),
                 common.s3_uri("transcripts", V1 + ".txt"): T1.encode(), common.s3_uri("transcripts", V2 + ".txt"): T2.encode()}

        def s3list(u):
            return [k.rsplit("/", 1)[1] for k in store if k.startswith(u.rstrip("/") + "/")]

        with tempfile.TemporaryDirectory() as d:
            posts, work, out = os.path.join(d, "posts"), os.path.join(d, "work"), os.path.join(d, "out")
            ready = write.prepare(posts, work, lambda u: store[u], s3list, datetime.date(2027, 1, 5), log=lambda *_: None)
            self.assertEqual(ready, [topic["slug"]])
            prompt = open(os.path.join(work, topic["slug"], "prompt.md")).read()
            self.assertIn(V1, prompt)
            self.assertNotIn("{{", prompt)
            json.dump(good_post(), open(os.path.join(work, topic["slug"], "post.json"), "w"))
            msgs = []
            cfgp = os.path.join(ROOT, "site", "config.json")
            self.assertEqual(write.finish(topic["slug"], posts, out, work, cfgp, HUB, log=msgs.append, rebuild_hub=False), 0, msgs)
            self.assertTrue(os.path.exists(os.path.join(out, "video-notes", topic["slug"], "index.html")))
            # once the post exists, prepare skips the topic
            self.assertEqual(write.prepare(posts, work, lambda u: store[u], s3list, datetime.date(2027, 1, 5), log=lambda *_: None), [])
            bad = good_post()
            bad["products"].append({"name": "Nope", "video_id": V1, "context": "x"})
            json.dump(bad, open(os.path.join(work, topic["slug"], "post.json"), "w"))
            self.assertEqual(write.finish(topic["slug"], posts, out, work, cfgp, HUB, log=lambda *_: None, rebuild_hub=False), 1)


class FetchTests(unittest.TestCase):
    def test_run_uploads_ok_and_failed_markers(self):
        puts = {}
        queue = json.dumps({"topics": [{"videos": [{"id": V1}, {"id": V2}, {"id": "CCCCCCCCCCC"}]}]}).encode()
        orig = (common.s3_list, common.s3_get, common.s3_exists, common.s3_put)
        common.s3_list = lambda u, p: ["2026-12-01.json", "2027-01-02.json"]
        common.s3_get = lambda u, p: queue
        common.s3_exists = lambda u, p: u.endswith("CCCCCCCCCCC.txt")
        common.s3_put = lambda u, d, p: puts.update({u.rsplit("/", 1)[1]: d})

        def fetch(v):
            if v == V2:
                raise RuntimeError("blocked")
            return "word " * 60
        try:
            fetch_transcripts.run("p", fetch=fetch, log=lambda *_: None)
        finally:
            common.s3_list, common.s3_get, common.s3_exists, common.s3_put = orig
        self.assertEqual(sorted(puts), [V1 + ".txt", V2 + ".failed.txt"])
        self.assertEqual(puts[V2 + ".failed.txt"], b"RuntimeError")


if __name__ == "__main__":
    unittest.main()
