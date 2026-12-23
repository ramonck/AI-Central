"""Notifications on the phone or computer when something is ready or needs the owner (Web Push).

What passes through Apple, Google, Mozilla or Microsoft is only an empty "wake up": web/sw.js then asks this server what happened.
Each server has its own signing key, made from the history key, so there is nothing else to store.
"""
import base64
import ctypes
import hashlib
import hmac
import json
import re
import sys
import time
from urllib.parse import urlsplit

import vault
from core import Refused, insert, lock, one, person, setting, sql
from fetch import fetch
from providers import ApiError

# The server calls an address that comes from a browser, so it must belong to one of the known services
SERVICES = re.compile(r"https://([\w-]+\.)*(fcm\.googleapis\.com|push\.apple\.com|push\.services\.mozilla\.com|notify\.windows\.com)/[!-~]{1,900}")
MAX_DEVICES = 10
SETTLE = 10  # seconds: a finished task may still turn into a question
ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_signed = {}  # service: (until, header)
_news = {}  # person: what the last notification was about


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def secret():
    if vault._key is None:
        vault.load()
    return int.from_bytes(hmac.new(vault._key, b"skynet notifications", hashlib.sha512).digest(), "big") % (ORDER - 1) + 1


def pair():
    """OpenSSL's P-256 key of this server, and its public half as browsers want it. The caller frees it."""
    c, p, i = vault.library(), ctypes.c_void_p, ctypes.c_int
    for f, result, args in (
            ("BN_bin2bn", p, [ctypes.c_char_p, i, p]), ("BN_clear_free", None, [p]), ("EC_KEY_new_by_curve_name", p, [i]), ("EC_KEY_free", None, [p]),
            ("EC_KEY_get0_group", p, [p]), ("EC_POINT_new", p, [p]), ("EC_POINT_free", None, [p]), ("EC_POINT_mul", i, [p, p, p, p, p, p]),
            ("EC_KEY_set_private_key", i, [p, p]), ("EC_KEY_set_public_key", i, [p, p]), ("EC_POINT_point2oct", ctypes.c_size_t, [p, p, i, p, ctypes.c_size_t, p]),
            ("ECDSA_size", i, [p]), ("ECDSA_sign", i, [i, ctypes.c_char_p, i, p, ctypes.POINTER(ctypes.c_uint), p])):
        getattr(c, f).restype, getattr(c, f).argtypes = result, args
    number, key = c.BN_bin2bn(secret().to_bytes(32, "big"), 32, None), c.EC_KEY_new_by_curve_name(415)  # 415: P-256
    group = c.EC_KEY_get0_group(key)
    point, out = c.EC_POINT_new(group), ctypes.create_string_buffer(65)
    ok = c.EC_POINT_mul(group, point, number, None, None, None) == 1 and c.EC_KEY_set_private_key(key, number) == 1 \
        and c.EC_KEY_set_public_key(key, point) == 1 and c.EC_POINT_point2oct(group, point, 4, out, 65, None) == 65
    c.EC_POINT_free(point)
    c.BN_clear_free(number)
    if not ok:
        c.EC_KEY_free(key)
        raise vault.VaultError("OpenSSL failed.")
    return key, out.raw


def public_key():
    if not vault.library():
        return b64(vault.package().public(secret()))
    key, public = pair()
    vault.library().EC_KEY_free(key)
    return b64(public)


def sign(text):
    """ES256: the two numbers of the signature, 32 bytes each."""
    der, numbers, at = der_signature(hashlib.sha256(text).digest()), [], 2
    for _ in range(2):
        length = der[at + 1]
        numbers.append(int.from_bytes(der[at + 2:at + 2 + length], "big").to_bytes(32, "big"))
        at += 2 + length
    return b"".join(numbers)


def der_signature(digest):
    if not vault.library():
        return vault.package().sign(secret(), digest)
    c, (key, _) = vault.library(), pair()
    try:
        out, size = ctypes.create_string_buffer(c.ECDSA_size(key)), ctypes.c_uint()
        if c.ECDSA_sign(0, digest, 32, out, ctypes.byref(size), key) != 1:
            raise vault.VaultError("OpenSSL failed.")
    finally:
        c.EC_KEY_free(key)
    return out.raw[:size.value]


def authorization(service):
    """Services ask not to receive a new signature more than once per hour."""
    until, header = _signed.get(service, (0, ""))
    if until < time.time():
        until = time.time() + 6 * 3600
        # `sub` is meant for a contact of the operator. Nothing personal goes there
        claims = {"aud": service, "exp": int(until + 3600), "sub": "mailto:skynet@example.com"}
        text = ".".join(b64(json.dumps(x, separators=(",", ":")).encode()) for x in ({"typ": "JWT", "alg": "ES256"}, claims))
        header = f"vapid t={text}.{b64(sign(text.encode()))}, k={public_key()}"
        _signed[service] = until, header
    return header


def add(address):
    if not isinstance(address, str) or not SERVICES.fullmatch(address):
        raise Refused("push_service", "This browser uses a notification service that Skynet does not know.")
    with lock:
        devices = sql("SELECT * FROM devices")
        if any(d["address"] == address for d in devices):
            return
        if len(devices) >= MAX_DEVICES:
            sql("DELETE FROM devices WHERE id=?", min(d["id"] for d in devices))
        if not devices:  # what happened before is not news
            mark(time.time())
        insert("INSERT INTO devices(address,added) VALUES(?,?)", address, time.time())


def remove(address):
    for d in sql("SELECT * FROM devices"):
        if d["address"] == address:
            sql("DELETE FROM devices WHERE id=?", d["id"])


def mark(when):
    sql("INSERT OR REPLACE INTO settings VALUES('notified',?)", str(when))


def happened(since, until):
    """What the owner wants to know, oldest first: kind is ready, failed or question; place is where the page shows it."""
    out = []
    for t in sql("SELECT prompt, status, purpose, project_id, shared, finished FROM tasks WHERE finished>? AND finished<=? AND chat<2 AND (grp IS NULL OR part=parts) AND "
                 "((status IN ('done','failed','question') AND COALESCE(purpose,'build')='build') OR purpose IN ('ask','held')) AND "
                 "origin IN ('web','connector','schedule','shared')", since, until):
        kind = "question" if t["purpose"] in ("ask", "held") or t["status"] == "question" else "ready" if t["status"] == "done" else "failed"
        place = f"s{t['shared']}" if t["shared"] else t["project_id"] or "chat"
        out.append((t["finished"], kind, t["prompt"], place))
    for e in sql("SELECT c.name, e.stage, e.finished FROM episodes e JOIN channels c ON c.id=e.channel WHERE e.finished>? AND e.finished<=? AND e.trial=0 "
                 "AND e.stage IN ('done','failed')", since, until):
        out.append((e["finished"], "posted" if e["stage"] == "done" else "failed", e["name"], "channels"))
    for c in sql("SELECT title, request, status, project_id, updated FROM creations WHERE updated>? AND updated<=? AND status IN ('done','doubt','failed','question')", since, until):
        out.append((c["updated"], {"done": "ready", "doubt": "ready"}.get(c["status"], c["status"]), c["title"] or c["request"], c["project_id"]))
    return [{"at": at, "kind": kind, "title": " ".join(title.split())[:120], "place": place} for at, kind, title, place in sorted(out, key=lambda x: x[0])]


def wake():
    """Tell every device of this person that there is news. Returns how many accepted."""
    accepted = 0
    for d in sql("SELECT * FROM devices"):
        try:
            fetch(d["address"], {"Authorization": authorization("https://" + urlsplit(d["address"]).netloc), "TTL": "86400", "Urgency": "high", "Topic": "skynet"},
                  b"", "POST", timeout=20)
            accepted += 1
        except ApiError as e:
            if e.status in (404, 410):  # the person turned it off in the browser
                sql("DELETE FROM devices WHERE id=?", d["id"])
            else:
                print(f"notification: {e}", file=sys.stderr, flush=True)
    return accepted


def test():
    _news[person()] = [{"at": time.time(), "kind": "test", "title": "", "place": "account"}]
    if not wake():
        raise Refused("push_failed", "The notification service did not accept it. Turn notifications off and on again.")


def engine():
    """One pass for one person (see central.LOOPS)."""
    if not one("SELECT 1 FROM devices"):
        return
    now = time.time() - SETTLE
    found = happened(float(setting("notified", now)), now)
    mark(now)  # before sending: one missed is better than one repeated forever
    if found:
        _news[person()] = found[-20:]
        wake()


def news():
    """What the last notification was about, for web/sw.js."""
    return {"news": _news.get(person(), [])}


ACTIONS = {
    "/api/push/add": lambda d: add(d.get("address")),
    "/api/push/remove": lambda d: remove(d.get("address")),
    "/api/push/test": lambda d: test(),
}
