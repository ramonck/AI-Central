"""Settings, the Refused error and the SQLite database (all tables are in open_db)."""
import hashlib
import hmac
import os
import re
import sqlite3
import threading
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("SKYNET_DB", HERE / "data" / "central.db"))
TZ = ZoneInfo(os.environ.get("SKYNET_TZ", "UTC"))

KINDS = ("text", "code", "research")
LEVELS = ("simple", "medium", "hard")
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
VALID_NAME = re.compile(r"^[A-Za-z0-9._ -]{1,60}$")
VALID_MODEL = re.compile(r"^[A-Za-z0-9~@][A-Za-z0-9._:/@-]{0,100}$")

OFFLINE_AFTER = 120

lock = threading.RLock()
db = None


class Refused(Exception):
    """An error safe to show. `code` lets the web interface translate it."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def open_db():
    global db
    os.umask(0o077)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, check_same_thread=False, isolation_level=None, timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript("""
      PRAGMA journal_mode=WAL;
      PRAGMA secure_delete=ON;
      CREATE TABLE IF NOT EXISTS tasks(
        id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, prompt TEXT, context TEXT, edit INTEGER, computer TEXT,
        origin TEXT, status TEXT, stage TEXT DEFAULT 'do', executor TEXT, action TEXT, result TEXT, cancel INTEGER DEFAULT 0,
        created REAL, started REAL, finished REAL, beat REAL, kind TEXT, level TEXT, ai TEXT, pinned INTEGER,
        review INTEGER, reviewer TEXT, urgent INTEGER, schedule INTEGER, files TEXT, cost REAL DEFAULT 0, tokens INTEGER DEFAULT 0,
        live INTEGER DEFAULT 0);
      CREATE TABLE IF NOT EXISTS ais(name TEXT PRIMARY KEY, via TEXT, model TEXT, kinds TEXT, priority INTEGER,
        enabled INTEGER, level TEXT, provider TEXT, paid INTEGER, paused_until REAL DEFAULT 0,
        price_in REAL, price_out REAL);
      CREATE TABLE IF NOT EXISTS providers(name TEXT PRIMARY KEY, url TEXT, key TEXT);
      CREATE TABLE IF NOT EXISTS schedules(
        id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, prompt TEXT, kind TEXT, level TEXT, ai TEXT, review INTEGER,
        edit INTEGER, computer TEXT, frequency TEXT, day TEXT, hour TEXT, enabled INTEGER, next REAL);
      CREATE TABLE IF NOT EXISTS tokens(name TEXT PRIMARY KEY, type TEXT, hash TEXT);
      CREATE TABLE IF NOT EXISTS computers(name TEXT PRIMARY KEY, projects TEXT, vias TEXT, beat REAL);
      CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
      CREATE TABLE IF NOT EXISTS spending(month TEXT PRIMARY KEY, dollars REAL);
      CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, task INTEGER, at REAL, sender TEXT, receiver TEXT,
        type TEXT, text TEXT, model TEXT, tokens INTEGER, cost REAL, seconds REAL);
      CREATE INDEX IF NOT EXISTS messages_task ON messages(task);
      CREATE TABLE IF NOT EXISTS usage(day TEXT, ai TEXT, calls INTEGER, tokens INTEGER, cost REAL, unpriced INTEGER, PRIMARY KEY(day, ai));
      CREATE TABLE IF NOT EXISTS channels(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, idea TEXT, story TEXT, style TEXT, characters TEXT,
        format TEXT, language TEXT, serial INTEGER, scenes INTEGER, kids INTEGER, frequency TEXT, day TEXT, hour TEXT, accounts TEXT,
        enabled INTEGER, next REAL, created REAL);
      CREATE TABLE IF NOT EXISTS episodes(id INTEGER PRIMARY KEY AUTOINCREMENT, channel INTEGER, number INTEGER, trial INTEGER, due REAL,
        stage TEXT, task INTEGER, tries INTEGER DEFAULT 0, remakes INTEGER DEFAULT 0, retry REAL DEFAULT 0, script TEXT, notes TEXT, file TEXT,
        links TEXT, cost REAL DEFAULT 0, unseen INTEGER DEFAULT 0, problem TEXT, created REAL, finished REAL);
      CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT, who TEXT, name TEXT, keys TEXT, problem TEXT);
    """)
    for table, column in (  # columns added after the first version
            ("tasks", "cut INTEGER DEFAULT 0"), ("tasks", "patch TEXT"), ("tasks", "live INTEGER DEFAULT 0"), ("tasks", "saved INTEGER DEFAULT 0"),
            # quality: verify is ok, fixed, auto (free checks only), doubt or NULL (not checked); rounds counts corrections
            ("tasks", "verify TEXT"), ("tasks", "notes TEXT"), ("tasks", "rounds INTEGER DEFAULT 0"), ("tasks", "recalled INTEGER DEFAULT 0"),
            ("tasks", "criteria TEXT"), ("tasks", "check_cost REAL DEFAULT 0"), ("tasks", "check_tokens INTEGER DEFAULT 0"),  # both also inside cost and tokens
            ("ais", "price_in REAL"), ("ais", "price_out REAL")):
        if column.split()[0] not in [c["name"] for c in sql(f"PRAGMA table_info({table})")]:
            sql(f"ALTER TABLE {table} ADD COLUMN {column}")
    if not one("SELECT 1 FROM settings WHERE key='seeded'"):
        sql("INSERT INTO ais VALUES('Claude','claude',NULL,'text,code,research',1,1,NULL,NULL,0,0,NULL,NULL)")
        sql("INSERT INTO ais VALUES('ChatGPT','codex',NULL,'text,code,research',2,1,NULL,NULL,0,0,NULL,NULL)")
        sql("INSERT INTO settings VALUES('seeded','1')")


def sql(query, *args):
    with lock:
        return db.execute(query, args).fetchall()


def insert(query, *args):
    """Run an INSERT and return the new id."""
    with lock:
        return db.execute(query, args).lastrowid


def one(query, *args):
    rows = sql(query, *args)
    return rows[0] if rows else None


def setting(key, default=None):
    row = one("SELECT value FROM settings WHERE key=?", key)
    return row["value"] if row else default


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def token_owner(token, kind):
    wanted, found = digest(token), None
    for row in sql("SELECT name, hash FROM tokens WHERE type=?", kind):
        if hmac.compare_digest(row["hash"], wanted):
            found = row["name"]
    return found


def hash_password(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()
