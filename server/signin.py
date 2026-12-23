"""Which person a browser belongs to: sign in, join with an invitation, sign out."""
import secrets
import threading
import time
from http.cookies import SimpleCookie

import people
from core import LOCAL, Refused, digest

SESSION_SECONDS = (365 if LOCAL else 7) * 86400  # when the person chose to stay signed in
SHORT_SESSION = 12 * 3600  # otherwise: until the browser closes, and at most this
bad_logins = []  # (when, name)
login_lock = threading.Lock()


class SignIn:
    """Part of routes.WebHandler."""

    def parse_request(self):
        """On the owner's machine there is no private network in front, so another site must not reach this one under its own name."""
        if not super().parse_request():
            return False
        if LOCAL and self.headers.get("Host") not in [f"{name}:{self.server.server_port}" for name in ("127.0.0.1", "localhost")]:
            self.fail(403, "origin", "origin refused")
            return False
        return True

    def cookie(self):
        try:
            return digest(SimpleCookie(self.headers.get("Cookie", ""))["session"].value)
        except Exception:
            return None

    def signed_in(self):
        """The id of the person this browser belongs to now, or None."""
        found = people.rows("SELECT p.id FROM sessions s JOIN people p ON p.id=s.person AND p.password IS s.password WHERE s.hash=? AND s.ends>?",
                            self.cookie(), time.time())  # s.password: the scrambled one it began with
        return found[0]["id"] if found else None

    def sign_out(self):
        people.rows("DELETE FROM sessions WHERE hash=?", self.cookie())  # only this browser

    def login(self):
        """Sign in, or make an account with an invitation. Either way the cookie says who this browser belongs to."""
        d = self.read_json(2_000)
        if d is None:
            return
        now, name = time.time(), people.key_of(str(d.get("name", "")))
        try:
            with login_lock:  # one attempt at a time
                bad_logins[:] = [x for x in bad_logins if now - x[0] < 900]
                if sum(x[1] == name for x in bad_logins) >= 8 or len(bad_logins) >= 100:
                    return self.fail(429, "too_many", "Too many attempts. Wait 15 minutes.")
                p = people.join(d.get("code"), d.get("name"), d.get("password")) if self.path == "/api/join" else \
                    people.sign_in(d.get("name"), d.get("password"))
                if not p:
                    bad_logins.append((now, name))
                    return self.fail(401, "wrong_password", "Wrong name or password.")
        except Refused as e:
            if e.code == "bad_invite":
                bad_logins.append((now, name))
            return self.fail(400, e.code, str(e))
        self.admit(p, d.get("keep") is True)

    def enter(self):
        d = self.read_json(2_000)
        if d is not None:
            p = people.enter(d.get("code"))
            self.admit(p, True) if p else self.fail(401, "login", "open Skynet again from its icon")

    def admit(self, p, keep):
        now, cookie = time.time(), secrets.token_urlsafe(32)
        people.rows("DELETE FROM sessions WHERE ends<?", now)
        people.rows("INSERT INTO sessions VALUES(?,?,?,?)", digest(cookie), now + (SESSION_SECONDS if keep else SHORT_SESSION), p["id"], p["password"])
        age = f"Max-Age={SESSION_SECONDS}; " if keep else ""
        self.send(200, {"ok": True}, extra=[("Set-Cookie", f"session={cookie}; Path=/; {age}HttpOnly; {'' if LOCAL else 'Secure; '}SameSite=Strict")])
