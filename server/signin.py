"""Which person a browser belongs to: sign in, join with an invitation, sign out."""
import secrets
import threading
import time
from http.cookies import SimpleCookie

import people
from core import Refused, digest, lock

SESSION_SECONDS = 7 * 86400  # when the person chose to stay signed in
SHORT_SESSION = 12 * 3600  # otherwise: until the browser closes, and at most this
sessions = {}  # digest of the cookie: (when it ends, person, the password it began with)
bad_logins = []  # (when, name)
login_lock = threading.Lock()


class SignIn:
    """Part of routes.WebHandler."""

    def cookie(self):
        try:
            return digest(SimpleCookie(self.headers.get("Cookie", ""))["session"].value)
        except Exception:
            return None

    def signed_in(self):
        """The id of the person this browser belongs to now, or None."""
        with lock:
            ends, who, password = sessions.get(self.cookie(), (0, 0, None))
        p = people.find(who) if ends > time.time() else None
        return who if p and p["password"] == password else None

    def sign_out(self):
        with lock:  # only this browser
            sessions.pop(self.cookie(), None)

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
        keep, cookie = d.get("keep") is True, secrets.token_urlsafe(32)
        with lock:
            for k in [k for k, v in sessions.items() if v[0] < now]:
                del sessions[k]
            sessions[digest(cookie)] = (now + (SESSION_SECONDS if keep else SHORT_SESSION), p["id"], p["password"])
        age = f"Max-Age={SESSION_SECONDS}; " if keep else ""
        self.send(200, {"ok": True}, extra=[("Set-Cookie", f"session={cookie}; Path=/; {age}HttpOnly; Secure; SameSite=Strict")])
