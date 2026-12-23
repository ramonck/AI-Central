"""The people of this server: accounts, invitations and tokens, in people.db. What each one has is in their own database.

Person 1 installed the server and manages accounts. That gives no access to what the others have.
"""
import getpass
import hmac
import json
import secrets
import sqlite3
import time
import unicodedata

import core
from core import Refused, VALID_NAME, acting, digest, hash_password, lock, open_db, person, setting, sql

MAX_PEOPLE = 50
INVITE_SECONDS = 7 * 86400
MIN_PASSWORD = 12
NOT_NAMES = {"web", "connector", "schedule", "owner", "shared"}  # the history uses these words for where a request came from
_db = None


def rows(query, *args):
    with lock:
        return _db.execute(query, args).fetchall()


def start(unlock=True):
    """Open the accounts and everyone's database. An older install becomes the first person, who keeps their data, password and tokens."""
    global _db
    with lock:
        if _db:
            _db.close()
        open_db(unlock, who=1)
        _db = sqlite3.connect(core.DB_PATH.parent / "people.db", check_same_thread=False, isolation_level=None, timeout=10)
        _db.row_factory = sqlite3.Row
        _db.executescript("""
          PRAGMA journal_mode=WAL;
          PRAGMA secure_delete=ON;
          CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, key TEXT UNIQUE, password TEXT, created REAL, seen REAL, lang TEXT, theme TEXT);
          CREATE TABLE IF NOT EXISTS invites(id INTEGER PRIMARY KEY AUTOINCREMENT, hash TEXT UNIQUE, created REAL);
          CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY, ends REAL, person INTEGER, password TEXT);
          CREATE TABLE IF NOT EXISTS doors(hash TEXT PRIMARY KEY, ends REAL);
          CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY, person INTEGER, name TEXT, type TEXT, UNIQUE(person, name));
          CREATE TABLE IF NOT EXISTS shares(id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER, project INTEGER, guest INTEGER, role TEXT,
            UNIQUE(owner, project, guest));
        """)
        with acting(1):
            _db.execute("BEGIN IMMEDIATE")
            try:
                if not _db.execute("SELECT 1 FROM people").fetchone():
                    _db.execute("INSERT INTO people(id,password,created) VALUES(1,?,?)", (setting("password"), time.time()))
                    _db.executemany("INSERT INTO tokens(hash,person,name,type) VALUES(?,1,?,?)",
                                    [(t["hash"], t["name"], t["type"]) for t in sql("SELECT * FROM tokens")])
                _db.execute("COMMIT")
            except BaseException:
                _db.execute("ROLLBACK")
                raise
            sql("DELETE FROM settings WHERE key='password'")  # they live here now
            sql("DELETE FROM tokens")
            old = core.DB_PATH.parent / "channels"  # where files were when there was one person
            if old.exists() and not (core.home() / "channels").exists():
                old.rename(core.home() / "channels")
        for p in rows("SELECT id FROM people WHERE id>1"):
            open_db(unlock, who=p["id"])
        core.sweep(everyone())


def demo():
    with acting(1):
        return setting("demo") == "1"


def everyone():
    return [p["id"] for p in rows("SELECT id FROM people ORDER BY id")]


def find(who):
    found = rows("SELECT * FROM people WHERE id=?", who)
    return found[0] if found else None


def current():
    """The account this thread works for."""
    p = find(person())
    if not p:
        raise core.Gone("The account was removed.")
    return p


def key_of(name):
    """Ana, ANA and `Ana ` are the same person."""
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


def by_name(name):
    found = rows("SELECT * FROM people WHERE key=?", key_of(name)) if isinstance(name, str) else None
    return found[0] if found else None


def unnamed():
    """The first person before their first sign-in: the name typed with the right password becomes theirs."""
    found = rows("SELECT * FROM people WHERE id=1 AND key IS NULL")
    return found[0] if found else None


def check_name(name):
    name = " ".join(name.split()) if isinstance(name, str) else ""
    if not 2 <= len(name) <= 40 or not name.isprintable() or key_of(name) in NOT_NAMES:
        raise Refused("person_name", "Use a name of 2 to 40 characters.")
    if by_name(name):
        raise Refused("person_taken", "Someone here already uses that name. Add your surname.")
    return name


def scramble(password):
    if not isinstance(password, str) or not MIN_PASSWORD <= len(password) <= 200:
        raise Refused("weak_password", f"Use a password of at least {MIN_PASSWORD} characters.")
    salt = secrets.token_hex(16)
    return f"{salt}:{hash_password(password, salt)}"


def right_password(p, password):
    """Takes as long for someone who does not exist, so the answer does not reveal who has an account."""
    salt, wanted = (p["password"] if p and p["password"] else "00:").split(":")
    given = password if isinstance(password, str) and len(password) <= 200 else ""
    return hmac.compare_digest(hash_password(given, salt), wanted)


def sign_in(name, password):
    """The person, or None."""
    p = by_name(name)
    new = None if p else unnamed()
    if not right_password(p or new, password):
        return None
    if new:
        name = check_name(name)
        rows("UPDATE people SET name=?, key=? WHERE id=1 AND key IS NULL", name, key_of(name))
    rows("UPDATE people SET seen=? WHERE id=?", time.time(), (p or new)["id"])
    return find((p or new)["id"])


def door():
    """A code that opens the page once, in the next two minutes. Only for the owner's own machine, where who can read these files is the owner."""
    code = secrets.token_urlsafe(32)
    rows("DELETE FROM doors WHERE ends<?", time.time())
    rows("INSERT INTO doors VALUES(?,?)", digest(code), time.time() + 120)
    return code


def enter(code):
    """The person behind a code of `door`, or None."""
    with lock:
        if not core.LOCAL or not isinstance(code, str) or not rows("SELECT 1 FROM doors WHERE hash=? AND ends>?", digest(code), time.time()):
            return None
        rows("DELETE FROM doors WHERE hash=?", digest(code))
    if unnamed():
        name = key_of(getpass.getuser()).title()
        try:
            name = check_name(name)
        except Refused:
            name = "Owner"
        rows("UPDATE people SET name=?, key=? WHERE id=1", name, key_of(name))
    rows("UPDATE people SET seen=? WHERE id=1", time.time())
    return find(1)


def set_password(who, password):
    """Signs the person out everywhere, because each session remembers the password it began with."""
    rows("UPDATE people SET password=? WHERE id=?", scramble(password), who)


def change_password(old, new):
    if not right_password(current(), old):
        raise Refused("wrong_password", "Wrong password.")
    set_password(person(), new)


def only_first():
    if person() != 1:
        raise Refused("not_allowed", "Only the person who installed this server can do that.")


def invite():
    only_first()
    code = secrets.token_urlsafe(24)
    with lock:
        rows("DELETE FROM invites WHERE created<?", time.time() - INVITE_SECONDS)
        if len(everyone()) + rows("SELECT COUNT(*) n FROM invites")[0]["n"] >= MAX_PEOPLE:
            raise Refused("too_many_people", f"This server has a limit of {MAX_PEOPLE} people.")
        rows("INSERT INTO invites(hash,created) VALUES(?,?)", digest(code), time.time())
    return code


def cancel_invite(invite_id):
    only_first()
    rows("DELETE FROM invites WHERE id=?", invite_id if type(invite_id) is int else 0)


def join(code, name, password):
    """An invitation makes one account, once."""
    scrambled = scramble(password)
    with lock:
        found = rows("SELECT id FROM invites WHERE hash=? AND created>?", digest(code) if isinstance(code, str) else "", time.time() - INVITE_SECONDS)
        if not found:
            raise Refused("bad_invite", "This invitation was already used or has expired. Ask for another.")
        name = check_name(name)
        _db.execute("BEGIN IMMEDIATE")
        try:
            who = _db.execute("INSERT INTO people(name,key,password,created,seen) VALUES(?,?,?,?,?)",
                              (name, key_of(name), scrambled, time.time(), time.time())).lastrowid
            _db.execute("DELETE FROM invites WHERE id=?", (found[0]["id"],))
            open_db(who=who)
            _db.execute("COMMIT")
        except BaseException:
            _db.execute("ROLLBACK")
            raise
    return find(who)


def erase(who):
    if who == 1:
        raise Refused("first_person", "The person who installed the server cannot be removed.")
    with lock:
        rows("DELETE FROM tokens WHERE person=?", who)
        rows("DELETE FROM shares WHERE owner=? OR guest=?", who, who)
        rows("DELETE FROM sessions WHERE person=?", who)
        rows("DELETE FROM people WHERE id=?", who)
        core.erase_person(who)


def remove(who, password):
    """The first person removes an account; anyone removes their own. Deletes everything it has. Asks for the password of who is asking."""
    if who != person():
        only_first()
    if type(who) is not int or not find(who):
        raise Refused("no_person", "Person not found.")
    if not right_password(current(), password):
        raise Refused("wrong_password", "Wrong password.")
    erase(who)


def token_owner(token, kind):
    """(person, name) of a computer or connector token."""
    found = rows("SELECT person, name FROM tokens WHERE hash=? AND type=?", digest(token), kind)
    return (found[0]["person"], found[0]["name"]) if found else None


def new_token(name, kind="computer"):
    """Shown once. A new token with the same name replaces the old one."""
    if kind not in ("computer", "connector") or not isinstance(name, str) or not VALID_NAME.match(name):
        raise Refused("bad_name", "Invalid name: use plain letters, numbers, spaces, dots or hyphens.")
    token = secrets.token_urlsafe(32)
    rows("INSERT OR REPLACE INTO tokens(hash,person,name,type) VALUES(?,?,?,?)", digest(token), person(), name, kind)
    return token


def remove_token(name):
    with lock:
        rows("DELETE FROM tokens WHERE person=? AND name=?", person(), name if isinstance(name, str) else "")
        sql("DELETE FROM computers WHERE name=?", name if isinstance(name, str) else "")


def set_cap(dollars):
    if type(dollars) not in (int, float) or not 0 <= dollars < 10_000:
        raise Refused("bad_cap", "Use a value from 0 to 9999.")
    sql("INSERT OR REPLACE INTO settings VALUES('cap',?)", json.dumps(round(dollars, 2)))


def prefer(d):
    """How this person likes the page, on any device."""
    for key, values in (("lang", ("en", "pt", "es")), ("theme", ("", "light", "dark"))):
        if key in d:
            if d[key] not in values:
                raise Refused("bad_request", f"Invalid {key}.")
            rows(f"UPDATE people SET {key}=? WHERE id=?", d[key], person())


def me():
    """What the page shows about whoever signed in. Only the first person sees who else has an account, and never what they have."""
    p = current()
    out = {"id": p["id"], "name": p["name"], "lang": p["lang"], "theme": p["theme"] or "", "local": core.LOCAL, "tokens": [dict(t) for t in rows("SELECT name, type FROM tokens WHERE person=? ORDER BY name", person())]}
    if p["id"] == 1:
        out["people"] = [dict(x) for x in rows("SELECT id, name, created, seen FROM people WHERE id>1 ORDER BY key")]
        out["invites"] = [dict(x) for x in rows("SELECT id, created FROM invites WHERE created>? ORDER BY id", time.time() - INVITE_SECONDS)]
    return out


# What the page may ask for, always on behalf of whoever is signed in.
ACTIONS = {
    "/api/invite": lambda d: {"code": invite()},
    "/api/invite/cancel": lambda d: cancel_invite(d.get("id")),
    "/api/person/remove": lambda d: remove(d.get("id"), d.get("password")),
    "/api/me/remove": lambda d: remove(person(), d.get("password")),
    "/api/me/prefer": prefer,
    "/api/me/password": lambda d: change_password(d.get("old"), d.get("password")),
    "/api/computer": lambda d: {"token": new_token(d.get("name"), d.get("type", "computer"))},
    "/api/computer/remove": lambda d: remove_token(d.get("name")),
    "/api/cap": lambda d: set_cap(d.get("cap")),
}
