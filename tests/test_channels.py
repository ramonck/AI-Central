"""Channels from the idea to the post, against local stand-ins for the AI services and the networks."""
import base64
import io
import json
import shutil
import threading
import time
import unittest
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import common
import channels
import core
import costs
import media
import networks
import posts
import script
import studio
import video

PLAN = {"story": "A keeper and a gull solve mysteries.", "style": "flat colors", "characters": [{"name": "Tobias", "look": "old man, yellow coat"}]}


def post(n=1, scenes=3, who=("Tobias",)):
    words = ["storm", "whale", "lantern", "market", "bridge", "clock"][n % 6]
    return {"title": f"Episode about the {words}", "caption": f"The {words}", "hashtags": ["#sea", "gull"], "summary": f"Tobias finds a {words}.",
            "new_characters": [], "scenes": [{"say": f"{words} {i} " * 3, "show": f"{words} number {i}", "who": list(who)} for i in range(scenes)]}


def sound():
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(b"\x10\x20" * 36000)
    return out.getvalue()


class Fake(BaseHTTPRequestHandler):
    calls, picture, fail = [], b"", {}

    def log_message(self, *args):
        pass

    def answer(self, data, code=200, headers=()):
        body = json.dumps(data).encode()
        self.send_response(code)
        for k, v in (("Content-Length", str(len(body))), *headers):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def handle_any(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        path = urlsplit(self.path).path
        self.calls.append((self.command, self.path, body, dict(self.headers)))
        here = f"http://127.0.0.1:{self.server.server_port}"
        if path in self.fail:
            return self.answer({"error": {"code": 1, "message": "private text", "errors": [{"reason": "quotaExceeded"}]}}, self.fail[path])
        if path.endswith(":generateContent"):
            voice = b"AUDIO" in body
            blob = {"mimeType": "audio/wav" if voice else "image/png", "data": base64.b64encode(sound() if voice else self.picture).decode()}
            return self.answer({"candidates": [{"content": {"parts": [{"inlineData": blob}]}}]})
        if path == "/chat/completions":
            return self.answer({"choices": [{"message": {"content": self.fail.get("eye", "OK")}}], "usage": {"cost": 0.001, "total_tokens": 10}})
        if path in ("/token", "/oauth/token/"):
            return self.answer({"access_token": "fresh", "refresh_token": "next"})
        if path == "/youtube/v3/channels":
            return self.answer({"items": [{"id": "UC1", "snippet": {"title": "Farol"}}]})
        if path == "/user/info/":
            return self.answer({"data": {"user": {"open_id": "tt1", "display_name": "farol"}}})
        if path == "/upload/youtube/v3/videos":
            return self.answer({}, headers=[("Location", here + "/put")])
        if path == "/put":
            return self.answer({"id": "abc123XYZ_-", "status": {"privacyStatus": "public"}})
        if path == "/post/publish/inbox/video/init/":
            return self.answer({"data": {"publish_id": "p", "upload_url": here + "/put"}})
        if path == "/me":
            return self.answer({"user_id": "77", "username": "farol"})
        if path == "/77/media":
            link = json.loads(body).get("video_url") or json.loads(body)["image_url"]
            Fake.seen = media.offered[link.rsplit("/", 1)[1]].read_bytes()
            return self.answer({"id": "box"})
        if path == "/box":
            return self.answer({"status_code": "FINISHED"})
        if path == "/77/media_publish":
            return self.answer({"id": "post"})
        if path == "/post":
            return self.answer({"permalink": "https://www.instagram.com/reel/x/"})
        self.answer({}, 404)

    do_GET = do_POST = do_PUT = handle_any


class Channels(common.Base):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        super().setUp()
        Fake.calls.clear()
        Fake.fail = {}
        raw = [b"\0" + bytes([40, 90, 160]) * 72 for _ in range(128)]
        Fake.picture = common.png(72, 128, raw)
        for name, value in (("GOOGLE", self.url + "/token"), ("TIKTOK", self.url), ("INSTAGRAM", self.url), ("YT", self.url),
                            ("UPLOADS", ("127.0.0.1",)), ("WAITS", (0,))):
            p = mock.patch.object(networks, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(studio, "GEMINI", self.url + "/")
        p.start()
        self.addCleanup(p.stop)
        self.openrouter()
        core.sql("INSERT INTO providers VALUES('gemini',?,'g-key')", self.url + "/chat/completions")
        core.sql("INSERT INTO settings VALUES('studio',?)", json.dumps(studio.SUGGESTED))
        self.addCleanup(shutil.rmtree, core.DB_PATH.parent / "channels", True)

    def account(self, network="youtube"):
        keys = {"token": "t" * 30, "since": time.time()} if network == "instagram" else {"client": "c", "secret": "s", "refresh": "r"}
        return networks.save_account(network, "77" if network == "instagram" else "UC1", "farol", keys)

    def channel(self, accounts=(), **changes):
        return channels.save_channel({"name": "Farol", "idea": "A lighthouse", "format": "video", "language": "en", "serial": True, "scenes": 3,
                                      "kids": False, "frequency": "daily", "hour": "18:00", "accounts": list(accounts), **changes})

    def episode(self):
        return core.one("SELECT * FROM episodes ORDER BY id DESC LIMIT 1")

    def reply(self, data, verify="ok", status="done", notes=None):
        """Stands in for the AI and the quality check, which have their own tests."""
        posts.run_channels()
        task = self.episode()["task"]
        core.sql("UPDATE tasks SET status=?, result=?, verify=?, notes=?, cost=0.01 WHERE id=?",
                 status, data if isinstance(data, str) else json.dumps(data), verify, notes, task)
        posts.run_channels()

    def finish(self, c, action="now", n=1):
        channels.change_channel(c, action)
        if self.episode()["stage"] == "plan":
            self.reply(PLAN)
        self.reply(post(n))
        for _ in range(3):
            posts.run_channels()
        return self.episode()

    @unittest.skipUnless(video.ready(), "needs ffmpeg")
    def test_from_idea_to_youtube(self):
        account = self.account()
        c = self.channel([account])
        e = self.finish(c)
        self.assertEqual((e["stage"], e["problem"]), ("done", None))
        self.assertEqual(json.loads(e["links"])[str(account)], {"link": "https://youtube.com/shorts/abc123XYZ_-", "state": "public"})
        sent = json.loads(next(x for x in Fake.calls if x[1].startswith("/upload/"))[2])
        self.assertTrue(sent["status"]["containsSyntheticMedia"])
        self.assertIs(sent["status"]["selfDeclaredMadeForKids"], False)
        f = video.facts(posts.folder(c, e["id"]), "post.mp4")
        self.assertEqual((f["streams"]["video"]["width"], f["streams"]["video"]["height"]), (720, 1280))
        self.assertGreater(f["seconds"], 5)
        # one portrait and three scenes, each scene with the portrait as reference
        pictures = [x for x in Fake.calls if b'"IMAGE"' in x[2]]
        self.assertEqual([x[2].count(b"inlineData") for x in pictures], [0, 1, 1, 1])
        self.assertGreater(e["cost"], 0.034 * 4)
        self.assertGreater(core.one("SELECT dollars FROM spending")["dollars"], 0.13)
        self.assertEqual([f.name for f in posts.folder(c, e["id"]).iterdir()], ["post.mp4"])
        # the next one continues, keeps the character and pays for no new portrait
        e = self.finish(c, n=2)
        self.assertEqual((e["number"], e["stage"]), (2, "done"))
        self.assertIn("Tobias finds a whale", core.one("SELECT prompt FROM tasks ORDER BY id DESC")["prompt"])
        self.assertEqual(sum(b'"IMAGE"' in x[2] for x in Fake.calls), 7)

    @unittest.skipUnless(video.ready(), "needs ffmpeg")
    def test_drawing_on_instagram(self):
        core.sql("INSERT INTO settings VALUES('media_url','https://files.example')")
        c = self.channel([self.account("instagram")], format="drawing")
        channels.change_channel(c, "now")
        self.reply(PLAN)
        self.reply(post(scenes=1))
        for _ in range(3):
            posts.run_channels()
        e = self.episode()
        self.assertEqual(e["stage"], "done", e["problem"])
        self.assertEqual(Fake.seen[:2], b"\xff\xd8")
        self.assertEqual(media.offered, {})  # nothing stays public after the post
        sent = json.loads(next(x for x in Fake.calls if x[1] == "/77/media")[2])
        self.assertIs(sent["is_ai_generated"], True)

    @unittest.skipUnless(video.ready(), "needs ffmpeg")
    def test_trial_posts_nothing(self):
        e = self.finish(self.channel([self.account()]), "trial")
        self.assertEqual((e["stage"], e["links"]), ("done", "{}"))
        self.assertTrue(channels.file_of(e["id"]).exists())
        self.assertFalse(any("/upload/" in x[1] for x in Fake.calls))
        self.assertEqual(posts.past(posts.find(e["channel"]), 5), [])

    def ready_to_publish(self, network="youtube"):
        account = self.account(network)
        c = self.channel([account])
        core.sql("UPDATE channels SET story='s', style='x', characters='[]' WHERE id=?", c)
        channels.change_channel(c, "now")
        e = self.episode()
        (posts.folder(c, e["id"]) / "post.mp4").write_bytes(b"video")
        core.sql("UPDATE episodes SET stage='publish', file='post.mp4', script=? WHERE id=?", json.dumps(post()), e["id"])
        return str(account)

    @unittest.skipUnless(video.ready(), "needs ffmpeg")
    def test_never_posts_twice(self):
        a = self.ready_to_publish()
        Fake.fail = {"/put": 503}  # it may have worked
        posts.run_channels()
        posts.run_channels()
        self.assertEqual(json.loads(self.episode()["links"])[a]["state"], "unknown")
        self.assertEqual(sum(x[1] == "/put" for x in Fake.calls), 1)
        # the server stopped in the middle of a post
        core.sql("UPDATE episodes SET stage='publish', links=?", json.dumps({a: {"state": "sending"}}))
        posts.run_channels()
        self.assertEqual(json.loads(self.episode()["links"])[a]["state"], "unknown")
        self.assertEqual(sum(x[1] == "/put" for x in Fake.calls), 1)

    @unittest.skipUnless(video.ready(), "needs ffmpeg")
    def test_clear_refusal_is_tried_again_and_hides_private_text(self):
        a = self.ready_to_publish()
        Fake.fail = {"/upload/youtube/v3/videos": 403}
        for _ in range(4):
            core.sql("UPDATE episodes SET retry=0")
            posts.run_channels()
        e = self.episode()
        self.assertEqual((e["stage"], json.loads(e["links"])[a]["tries"]), ("failed", 3))
        self.assertIn("quotaExceeded", e["problem"])
        self.assertNotIn("private text", e["problem"])

    @unittest.skipUnless(video.ready(), "needs ffmpeg")
    def test_tiktok_waits_for_the_owner(self):
        a = self.ready_to_publish("tiktok")
        posts.run_channels()
        self.assertEqual(json.loads(self.episode()["links"])[a]["state"], "inbox")
        self.assertEqual(json.loads(core.one("SELECT keys FROM accounts")["keys"])["refresh"], "next")

    @unittest.skipUnless(video.ready(), "needs ffmpeg")
    def test_a_script_that_is_not_approved_is_never_posted(self):
        c = self.channel([self.account()])
        channels.change_channel(c, "now")
        self.reply(PLAN)
        self.reply(post(), verify="doubt", notes="it contradicts post 1")
        posts.run_channels()
        self.assertIn("it contradicts post 1", core.one("SELECT prompt FROM tasks ORDER BY id DESC")["prompt"])
        self.reply(post(), verify=None)
        self.reply("not json")
        e = self.episode()
        self.assertEqual((e["stage"], e["problem"]), ("failed", "The answer was not valid JSON."))
        self.assertFalse([x for x in Fake.calls if "generateContent" in x[1]])

    @unittest.skipUnless(video.ready(), "needs ffmpeg")
    def test_bad_pictures_are_remade_once_then_dropped(self):
        core.sql("INSERT INTO ais(name,via,model,kinds,enabled,provider,paid) VALUES('Eye','api','m','text',1,'gemini',1)")
        core.sql("UPDATE settings SET value=? WHERE key='studio'", json.dumps({**studio.SUGGESTED, "eye": "Eye"}))
        Fake.fail = {"eye": "FIX: the hand has seven fingers"}
        e = self.finish(self.channel([self.account()]))
        self.assertEqual((e["stage"], e["remakes"]), ("failed", 1))
        self.assertIn("seven fingers", e["problem"])
        self.assertFalse(any("/upload/" in x[1] for x in Fake.calls))

    @unittest.skipUnless(video.ready(), "needs ffmpeg")
    def test_cap_and_schedule(self):
        c = self.channel([self.account()])
        channels.change_channel(c, "resume")
        posts.run_channels()
        self.assertIsNone(self.episode())
        core.sql("UPDATE channels SET next=?", time.time() + 1800)
        posts.run_channels()
        self.assertEqual(self.episode()["stage"], "plan")  # it starts before the hour
        posts.run_channels()
        self.assertEqual(core.one("SELECT COUNT(*) n FROM episodes")["n"], 1)
        core.sql("INSERT OR REPLACE INTO settings VALUES('cap','0.01')")
        core.sql("INSERT OR REPLACE INTO spending VALUES(?,1)", costs.month())
        self.reply(PLAN)
        self.reply(post())
        posts.run_channels()
        self.assertIn("cap", self.episode()["problem"])
        channels.change_channel(c, "pause")
        self.assertEqual(core.one("SELECT enabled FROM channels")["enabled"], 0)

    def test_rules_of_the_script(self):
        c = {"characters": PLAN["characters"], "format": "video", "scenes": 3, "language": "en"}
        good = script.read_script("```json\n" + json.dumps(post()) + "\n```", c, [])
        self.assertEqual(good["hashtags"], ["sea", "gull"])
        for bad, past in ((post(scenes=2), []), (post(who=["Nobody"]), []), (post(), [good]), ({**post(), "title": "x" * 101}, [])):
            with self.assertRaises(script.Bad):
                script.read_script(json.dumps(bad), c, past)
        script.read_script(json.dumps(post(2)), c, [good])
        self.assertEqual([script.verdict(x) for x in ("OK", " **OK.**\n", "FIX: no\nyes")], ["", "", "no\nyes"])
        self.assertTrue(script.verdict("OK, but the face is wrong"))
        lines = script.captions("one two three four five six seven eight nine ten eleven twelve", 6)
        self.assertEqual((lines[0][0], lines[-1][1]), (0.0, 6.0))
        self.assertTrue(all(len(x[2]) <= 34 for x in lines))

    def test_connect_accounts(self):
        address = networks.start("youtube", "client-123", "secret-123")
        q = parse_qs(urlsplit(address).query)
        self.refused("bad_return", networks.finish, networks.BACK + "?code=x&state=other")
        networks.finish(networks.BACK + f"?state={q['state'][0]}&code=the-code")
        self.refused("bad_return", networks.finish, networks.BACK + f"?state={q['state'][0]}&code=the-code")  # each works once
        address = networks.start("tiktok", "client-123", "secret-123")
        self.assertRegex(parse_qs(urlsplit(address).query)["code_challenge"][0], r"\A[0-9a-f]{64}\Z")
        networks.finish(networks.BACK + f"?state={parse_qs(urlsplit(address).query)['state'][0]}&code=c")
        self.refused("no_media_url", networks.connect_instagram, "t" * 40)
        core.sql("INSERT INTO settings VALUES('media_url','https://files.example')")
        networks.connect_instagram("t" * 40)
        self.assertEqual([a["network"] for a in networks.list_accounts()], ["instagram", "tiktok", "youtube"])
        stored = [r[0] for r in core.db.execute("SELECT CAST(keys AS BLOB) FROM accounts")]
        self.assertFalse(any(b"secret-123" in x or b"tttt" in x for x in stored))  # encrypted in the database
        self.assertNotRegex(json.dumps(channels.state()), r"secret-123|g-key|tttt|next\"")

    def test_public_port_gives_only_what_is_being_posted(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), media.MediaHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        file = core.DB_PATH.parent / "post.mp4"
        file.write_bytes(bytes(range(100)))
        name, _ = media.offer(file)
        base = f"http://127.0.0.1:{server.server_port}/"
        from fetch import ApiError, fetch
        self.assertEqual(fetch(base + name)[1], bytes(range(100)))
        self.assertEqual(fetch(base + name, {"Range": "bytes=10-19"})[1], bytes(range(10, 20)))
        self.assertEqual(fetch(base + name, {"Range": "bytes=-5"})[1], bytes(range(95, 100)))
        media.withdraw(name)
        for path in (name, "", "test.db", "../test.db", "api/state"):
            with self.assertRaises(ApiError):
                fetch(base + path)

    def test_wrong_requests(self):
        youtube = self.account()
        for code, changes in (("channel_idea", {"idea": " "}), ("bad_schedule", {"hour": "25:00"}), ("only_instagram", {"format": "drawing", "accounts": [youtube]}),
                              ("bad_request", {"accounts": [999]}), ("bad_request", {"scenes": 50})):
            self.refused(code, self.channel, **changes)
        core.sql("DELETE FROM settings WHERE key='studio'")
        self.refused("studio_missing", self.channel)


if __name__ == "__main__":
    unittest.main()
