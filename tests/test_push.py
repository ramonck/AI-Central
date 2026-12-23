"""Notifications: what counts as news, who receives it, and the signature the services check."""
import base64
import json
import time
import unittest
from unittest import mock

from common import Base
import core
import projects
import push
import tasks
from providers import ApiError

PHONE = "https://web.push.apple.com/abc"


class Push(Base):
    def setUp(self):
        super().setUp()
        self.connect()
        push._signed.clear()
        push._news.clear()
        self.sent = []
        p = mock.patch.object(push, "fetch", lambda url, headers, body, method, timeout: self.sent.append((url, headers, body)))
        p.start()
        self.addCleanup(p.stop)

    def finished(self, status="done", seconds=20, **values):
        t, _ = tasks.create_task(values.pop("prompt", "Write a poem"), **values)
        core.sql("UPDATE tasks SET status=?, finished=? WHERE id=?", status, time.time() - seconds, t)
        return t

    def on(self):
        push.add(PHONE)
        push.mark(time.time() - 60)

    def test_only_known_services(self):
        for bad in (None, "http://web.push.apple.com/x", "https://127.0.0.1/x", "https://web.push.apple.com.evil.com/x", "https://evil.com/web.push.apple.com/x",
                    "https://evil.com#.push.apple.com/x", "https://a@web.push.apple.com/x", "https://web.push.apple.com:22/x", PHONE + "\nx"):
            self.refused("push_service", push.add, bad)
        for good in (PHONE, "https://fcm.googleapis.com/fcm/send/a:b-c", "https://updates.push.services.mozilla.com/wpush/v2/x", "https://wns2-by3p.notify.windows.com/w/?token=x%3d"):
            push.add(good)
        push.add(PHONE)
        self.assertEqual(core.one("SELECT COUNT(*) n FROM devices")["n"], 4)
        self.assertIs(type(core.db.execute("SELECT address FROM devices").fetchone()[0]), bytes)
        push.remove(PHONE)
        self.assertEqual(core.one("SELECT COUNT(*) n FROM devices")["n"], 3)

    def test_news_once_and_nothing_private_goes_out(self):
        self.finished()
        push.engine()
        self.assertEqual(self.sent, [])  # no device
        self.on()
        push.engine()
        push.engine()
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0][2], b"")
        self.assertNotIn("poem", str(self.sent))
        self.assertEqual([(n["kind"], n["title"], n["place"]) for n in push.news()["news"]], [("ready", "Write a poem", "chat")])
        with core.acting(999):
            self.assertEqual(push.news(), {"news": []})

    def test_what_is_news(self):
        site = projects.ensure("site")["id"]
        self.on()
        self.finished("failed", project="site")
        self.finished("question")
        self.finished(project="site", purpose="ask")
        self.finished("cancelled")
        self.finished(origin="channel")
        self.finished(purpose="tidy")
        part = self.finished()  # one of the AIs that divide a request: only the last part is news
        core.sql("UPDATE tasks SET grp=?, part=1, parts=2 WHERE id=?", part, part)
        guest = self.finished(origin="shared", seconds=30)
        core.sql("UPDATE tasks SET shared=7 WHERE id=?", guest)
        self.finished(project="site", purpose="spec_ok")
        self.finished(seconds=0)  # too recent: may still become a question
        for status in ("running", "question", "doubt"):
            core.sql("INSERT INTO creations(project_id,title,request,status,updated) VALUES(?,'Game','x',?,?)", site, status, time.time() - 15)
        push.engine()
        self.assertEqual([(n["kind"], n["place"]) for n in push.news()["news"]], [("ready", "s7"), ("failed", site), ("question", "chat"), ("question", site), ("question", site), ("ready", site)])

    def test_a_device_that_is_gone_is_forgotten(self):
        self.on()
        for status, left in ((500, 1), (410, 0)):
            with mock.patch.object(push, "fetch", mock.Mock(side_effect=ApiError("x", status))):
                self.refused("push_failed", push.test)
            self.assertEqual(core.one("SELECT COUNT(*) n FROM devices")["n"], left)

    def test_signature(self):
        header = push.authorization("https://web.push.apple.com")
        self.assertEqual(header, push.authorization("https://web.push.apple.com"))
        token, key = header[len("vapid t="):].split(", k=")
        raw = lambda x: base64.urlsafe_b64decode(x + "=" * (-len(x) % 4))
        text, signature = token.rsplit(".", 1)
        claims = json.loads(raw(text.split(".")[1]))
        self.assertEqual(claims["aud"], "https://web.push.apple.com")
        self.assertLess(claims["exp"] - time.time(), 86400)
        self.assertEqual(key, push.public_key())
        # checked by other means than the ones that made it: the curve equations
        P, A = 2**256 - 2**224 + 2**192 + 2**96 - 1, -3
        G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296, 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)

        def add(a, b):
            if not a or not b:
                return a or b
            if a[0] == b[0] and (a[1] + b[1]) % P == 0:
                return None
            m = (3 * a[0]**2 + A) * pow(2 * a[1], -1, P) if a == b else (b[1] - a[1]) * pow(b[0] - a[0], -1, P)
            x = (m * m - a[0] - b[0]) % P
            return x, (m * (a[0] - x) - a[1]) % P

        def times(n, a):
            out = None
            while n:
                out, a, n = add(out, a) if n & 1 else out, add(a, a), n >> 1
            return out

        import hashlib
        point = raw(key)
        self.assertEqual((len(point), point[0], len(raw(signature))), (65, 4, 64))
        public = int.from_bytes(point[1:33], "big"), int.from_bytes(point[33:], "big")
        r, s = int.from_bytes(raw(signature)[:32], "big"), int.from_bytes(raw(signature)[32:], "big")
        z, w = int.from_bytes(hashlib.sha256(text.encode()).digest(), "big"), pow(s, -1, push.ORDER)
        self.assertEqual(add(times(z * w % push.ORDER, G), times(r * w % push.ORDER, public))[0] % push.ORDER, r)


if __name__ == "__main__":
    unittest.main()
