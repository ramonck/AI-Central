"""Connects a computer without copying a token: the installer asks, shows a short code, and the owner approves it on the page where they are signed in.
Requests live in memory for ten minutes. Until someone signed in approves one, it gives nothing."""
import hmac
import secrets
import threading
import time

import people
from core import Refused, VALID_NAME, acting, digest, person

SECONDS, MOST = 600, 20
LETTERS = "BCDFGHJKLMNPQRSTVWXZ"  # no vowels, so no words; nothing that looks like a digit
waiting = {}  # code: {"name", "claim": scrambled secret of that computer, "ends", "person", "replace"}
door = threading.Lock()


def fresh():
    for code in [c for c, r in waiting.items() if r["ends"] < time.time()]:
        del waiting[code]
    return waiting


def ask(d):
    """From a computer that nobody knows yet. `claim` is a secret it made; only it can collect the token."""
    name, claim = d.get("name"), d.get("claim")
    if not isinstance(name, str) or not VALID_NAME.match(name) or not isinstance(claim, str) or not 32 <= len(claim) <= 100:
        raise Refused("bad_request", "Invalid name.")
    with door:
        if len(fresh()) >= MOST:
            raise Refused("too_many", "Too many computers are waiting. Try again in ten minutes.")
        code = "".join(secrets.choice(LETTERS) for _ in range(8))
        waiting[code] = {"name": name, "claim": digest(claim), "ends": time.time() + SECONDS, "person": None, "replace": False}
    return {"code": code}


def collect(d):
    """The same computer, asking whether it was approved. The token is given once."""
    with door:
        found = fresh().get(d.get("code")) if isinstance(d.get("code"), str) else None
        if not found or not hmac.compare_digest(found["claim"], digest(str(d.get("claim")))):
            raise Refused("expired", "This request is no longer valid.")
        if found["person"] is None:
            return {"token": None}
        del waiting[d["code"]]
    with acting(found["person"]):
        taken = names() - (names(["computer"]) if found["replace"] else set())  # a second computer of the same name must not end the first, unless its owner said it is the same one
        name = next(n for n in (found["name"], *(f"{found['name'][:55]}-{i}" for i in range(2, 100))) if n not in taken)
        return {"token": people.new_token(name), "name": name}


def pending(code):
    found = fresh().get(code) if isinstance(code, str) else None
    if not found or found["person"] is not None:
        raise Refused("expired", "This request is no longer valid. Run the installer again.")
    return found


def names(kinds=("computer", "connector")):
    return {t["name"] for t in people.me()["tokens"] if t["type"] in kinds}


def approve(d):
    with door:
        pending(d.get("code")).update(person=person(), replace=d.get("replace") is True)


def see(d):
    with door:
        name = pending(d.get("code"))["name"]
    return {"name": name, "known": name in names(["computer"])}


OUTSIDE = {"/worker/pair": ask, "/worker/paired": collect}
ACTIONS = {"/api/pair": approve, "/api/pair/see": see}
