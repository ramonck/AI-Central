"""HTTP of the computers: `/worker/*`, always for the person who owns the token."""
import created
import creation
import optimize
import pairing
from core import Gone, Refused, acting
from costs import record_quota, record_quotas
from workers import heartbeat, locate, next_task, picture, report

REPORT = ("result", "tokens", "resets", "problems", "diff", "tested", "untouched", "limit")


class Computers:
    """Part of routes.WebHandler."""

    def newcomer(self):
        """A computer without a token yet. Browsers have no business here."""
        d = self.fail(403, "origin", "origin refused") if self.headers.get("Origin") else self.read_json(2_000)
        if d is None:
            return
        try:
            self.send(200, pairing.OUTSIDE[self.path](d))
        except Gone:
            self.fail(401, "token", "invalid token")
        except Refused as e:
            self.fail(400, e.code, str(e))

    def worker(self):
        if self.path in pairing.OUTSIDE:
            return self.newcomer()
        who = self.bearer("computer")
        if not who:
            return self.fail(401, "token", "invalid token")
        d = self.read_json(2_000_000)
        if d is None:
            return
        try:
            with acting(who[0]):  # a computer serves one person
                reply = self.serve(who[1], d)
        except Refused as e:
            return self.fail(400, e.code, str(e))
        except Gone:
            return self.fail(401, "token", "invalid token")
        self.send(200, reply) if reply else self.fail(404, "not_found", "not found")

    def serve(self, pc, d):
        if self.path == "/worker/next":
            record_quotas(d.get("quotas"))
            task = next_task(pc, d.get("projects"), d.get("vias"), d.get("slots"), d.get("can"))
            return {"task": task, "page": created.next_page() if d.get("browser") is True and not task else None}
        if self.path == "/worker/ran":
            return creation.act("/ran", d)
        if self.path == "/worker/beat":
            return {"cancel": heartbeat(pc, d.get("id"), d.get("action"), d.get("tokens"))}
        if self.path == "/worker/picture":
            return {"picture": picture(pc, d.get("id"), d.get("n"))}
        if self.path == "/worker/locate":
            return {"places": locate(pc, d.get("id"), d.get("map"))}
        if self.path == "/worker/chore":
            return optimize.received(d.get("id"), d.get("found"))
        if self.path == "/worker/report":
            record_quota("claude", d.get("quota"))
            report(pc, d.get("id"), d.get("status"), **{k: d[k] for k in REPORT if k in d})
            return {"ok": True}
