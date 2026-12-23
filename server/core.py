"""Settings, the Refused error and the databases: one SQLite file per person, so nobody's query can reach another's data.
All tables are in open_db; private text is encrypted, see SECRET. Accounts and shares are apart, in people.py."""
import hashlib
import os
import re
import shutil
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from zoneinfo import ZoneInfo

import vault

HERE = Path(__file__).resolve().parent
if not (HERE / "edits.py").exists():  # shared with the computers; the installer copies them here
    sys.path.append(str(HERE.parent / "computer"))
DB_PATH = Path(os.environ.get("SKYNET_DB", HERE / "data" / "central.db"))
TZ = ZoneInfo(os.environ.get("SKYNET_TZ", "UTC"))

KINDS = ("text", "code", "research")
LEVELS = ("simple", "medium", "hard")
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
VALID_NAME = re.compile(r"^[A-Za-z0-9._ -]{1,60}$")
VALID_MODEL = re.compile(r"^[A-Za-z0-9~@][A-Za-z0-9._:/@-]{0,100}$")

OFFLINE_AFTER = 120

# Columns with private text. Triggers encrypt them on every write and `sql` decrypts them on read, so the rest of the code
# sees normal text. In SQL never compare, search or measure these columns.
SECRET = {
    "tasks": ("prompt", "context", "result", "files", "patch", "action", "run", "notes", "criteria"),
    "schedules": ("prompt",),
    "projects": ("context", "spec"),
    "history": ("text",),
    "messages": ("text",),
    "creations": ("title", "request", "question", "analysis", "research_ask", "research", "prototype", "findings", "spec", "evals", "tests", "result",
                  "report", "notes", "check_notes"),
    "github": ("token",),
    "channels": ("idea", "story", "style", "characters"),
    "episodes": ("script", "notes", "problem", "links"),
    "accounts": ("keys",),
    "files": ("name", "key"),
}

lock = threading.RLock()
_open = {}  # person: connection
_thread = threading.local()  # .person is who this thread works for; without one, every query fails


class Refused(Exception):
    """An error safe to show. `code` lets the web interface translate it."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class Gone(Exception):
    """This thread works for nobody, or for someone whose account was removed."""


def person():
    """The id of the person this thread works for."""
    who = getattr(_thread, "person", None)
    if who is None:
        raise Gone("No person is set: use `with acting(id)`.")
    return who


@contextmanager
def acting(who):
    """Everything inside reads and writes only this person's data."""
    before, _thread.person = getattr(_thread, "person", None), who
    try:
        yield
    finally:
        _thread.person = before


def connection():
    try:
        return _open[person()]
    except KeyError:
        raise Gone("This person has no open database.") from None


def __getattr__(name):
    if name == "db":  # for tests: the database of the person this thread works for
        return connection()
    raise AttributeError(name)


def db_path(who):
    return DB_PATH if who == 1 else DB_PATH.parent / "people" / f"{who}.db"


def home():
    """A private folder for the files of this person."""
    connection()  # none for an account that was removed
    folder = DB_PATH.parent / "files" / str(person())
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def is_open(who):
    return who in _open


def erase_person(who):
    """Closes and deletes the database and the files of a person, for good."""
    with lock:
        if who in _open:
            _open.pop(who).close()
        for end in ("", "-wal", "-shm"):
            Path(str(db_path(who)) + end).unlink(missing_ok=True)
        shutil.rmtree(DB_PATH.parent / "files" / str(who), ignore_errors=True)


def sweep(known):
    """Files written while an account was being removed."""
    for folder in (DB_PATH.parent / "files").glob("*"):
        if folder.name.isdigit() and int(folder.name) not in known:
            shutil.rmtree(folder, ignore_errors=True)


def open_db(unlock=True, who=None):
    """The commands use unlock=False: they never touch private text and may not read the key.
    Without `who`, opens the first person's database and this thread goes on working for them (commands, demo, tests)."""
    if who is None:
        _thread.person = 1
    with lock, acting(who or 1):
        prepare(unlock)


def prepare(unlock):
    os.umask(0o077)
    path = db_path(person())
    path.parent.mkdir(parents=True, exist_ok=True)
    if person() in _open:
        _open.pop(person()).close()
    db = _open[person()] = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=10, cached_statements=16)  # small, because everyone has one open
    db.row_factory = sqlite3.Row
    db.executescript("""
      PRAGMA journal_mode=WAL;
      PRAGMA secure_delete=ON;
      PRAGMA cache_spill=OFF;
      PRAGMA cache_size=-256;
      PRAGMA temp_store=MEMORY;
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
      CREATE TABLE IF NOT EXISTS projects(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, repo TEXT, context TEXT, spec TEXT, version INTEGER DEFAULT 0, created REAL);
      CREATE TABLE IF NOT EXISTS history(
        id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, task_id INTEGER, kind TEXT, author TEXT, text TEXT, created REAL);
      CREATE TABLE IF NOT EXISTS github(login TEXT, token TEXT);
      CREATE INDEX IF NOT EXISTS history_project ON history(project_id, id);
      CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, key TEXT, place TEXT, kind TEXT, size INTEGER, chars INTEGER,
        pictures INTEGER, part INTEGER, created REAL);
      CREATE TABLE IF NOT EXISTS attached(file INTEGER, task INTEGER, schedule INTEGER, creation INTEGER);
      CREATE INDEX IF NOT EXISTS attached_task ON attached(task);
      CREATE TABLE IF NOT EXISTS vision(ai TEXT PRIMARY KEY, model TEXT, sees INTEGER);
      CREATE TABLE IF NOT EXISTS tokens(name TEXT PRIMARY KEY, type TEXT, hash TEXT);
      CREATE TABLE IF NOT EXISTS computers(name TEXT PRIMARY KEY, projects TEXT, vias TEXT, beat REAL);
      CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
      CREATE TABLE IF NOT EXISTS spending(month TEXT PRIMARY KEY, dollars REAL);
      CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, task INTEGER, at REAL, sender TEXT, receiver TEXT,
        type TEXT, text TEXT, model TEXT, tokens INTEGER, cost REAL, seconds REAL);
      CREATE INDEX IF NOT EXISTS messages_task ON messages(task);
      CREATE TABLE IF NOT EXISTS creations(
        id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, own INTEGER, title TEXT, request TEXT, question TEXT, asks INTEGER DEFAULT 0, urgent INTEGER,
        type TEXT, level TEXT, stage TEXT, status TEXT, task INTEGER, wait TEXT, tries INTEGER DEFAULT 0, rounds INTEGER DEFAULT 0, runs INTEGER DEFAULT 0,
        analysis TEXT, research_ask TEXT, research TEXT, prototype_ask TEXT, prototype TEXT, findings TEXT, spec TEXT, evals TEXT, tests TEXT, result TEXT,
        report TEXT, notes TEXT, verify TEXT, check_notes TEXT, author TEXT, cost REAL DEFAULT 0, tokens INTEGER DEFAULT 0, created REAL, updated REAL, finished REAL);
      CREATE TABLE IF NOT EXISTS quotas(ai TEXT, span TEXT, used REAL, resets REAL, PRIMARY KEY(ai, span));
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
            ("tasks", "project_id INTEGER"), ("tasks", "purpose TEXT"), ("tasks", "chat INTEGER DEFAULT 0"), ("tasks", "run TEXT"),
            ("tasks", "pictures INTEGER DEFAULT 0"), ("tasks", "creation INTEGER"), ("tasks", "step TEXT"),  # a stage of a creation
            ("tasks", "shared INTEGER"), ("tasks", "delivered INTEGER DEFAULT 0"),  # a request in a project of another person
            ("projects", "push INTEGER DEFAULT 0"), ("projects", "pull INTEGER"), ("ais", "price_in REAL"), ("ais", "price_out REAL")):
        if column.split()[0] not in [c["name"] for c in sql(f"PRAGMA table_info({table})")]:
            sql(f"ALTER TABLE {table} ADD COLUMN {column}")
    if not one("SELECT 1 FROM settings WHERE key='seeded'"):
        sql("INSERT INTO ais VALUES('Claude','claude',NULL,'text,code,research',1,1,NULL,NULL,0,0,NULL,NULL)")
        sql("INSERT INTO ais VALUES('ChatGPT','codex',NULL,'text,code,research',2,1,NULL,NULL,0,0,NULL,NULL)")
        sql("INSERT INTO settings VALUES('seeded','1')")
    if unlock:
        protect()


def protect():
    """Check the key, install the triggers, and encrypt whatever is still in the open."""
    db = connection()
    db.create_function("seal", 1, vault.seal)
    checked = one("SELECT 1 FROM settings WHERE key='key_check'")
    vault.load(create=not checked)
    if checked and setting("key_check") != "skynet":
        raise vault.VaultError(f"{vault.key_path()} is not the key that encrypted this database. Restore the right one from your copy.")
    changed = 0
    with lock:
        db.execute("BEGIN IMMEDIATE")
        try:
            if not checked:
                db.execute("INSERT INTO settings VALUES('key_check',seal('skynet'))")
            adopt_old_tasks()
            for table, columns in SECRET.items():
                sealed = f"UPDATE {table} SET " + ",".join(f"{c}=seal({c})" for c in columns)
                in_the_open = lambda row: " OR ".join(f"(typeof({row}{c})='text' AND {row}{c}!='')" for c in columns)
                for event, name in (("INSERT", "i"), ("UPDATE OF " + ",".join(columns), "u")):
                    db.execute(f"DROP TRIGGER IF EXISTS seal_{table}_{name}")
                    db.execute(f"CREATE TRIGGER seal_{table}_{name} AFTER {event} ON {table} WHEN {in_the_open('NEW.')} "
                               f"BEGIN {sealed} WHERE rowid=NEW.rowid; END")
                changed += db.execute(f"{sealed} WHERE {in_the_open('')}").rowcount
            # the permanent record of a project writes itself, whatever path a task takes
            for name, body in (
                    ("history_request", """AFTER INSERT ON tasks WHEN NEW.project_id IS NOT NULL AND COALESCE(NEW.purpose,'') NOT IN ('build','create')
                      BEGIN INSERT INTO history(project_id,task_id,kind,author,text,created)
                      VALUES(NEW.project_id,NEW.id,'request',NEW.origin,NEW.prompt,NEW.created); END"""),
                    ("history_answer", """AFTER UPDATE OF status ON tasks WHEN NEW.project_id IS NOT NULL AND NEW.finished IS NOT NULL
                      AND OLD.finished IS NULL AND COALESCE(NEW.result,'')!='' AND COALESCE(NEW.purpose,'')!='create'
                      BEGIN INSERT INTO history(project_id,task_id,kind,author,text,created) VALUES(NEW.project_id,NEW.id,
                      CASE WHEN NEW.status='failed' THEN 'failure' WHEN NEW.status='done' AND NEW.purpose='spec' THEN 'draft'
                      WHEN NEW.status='done' THEN 'answer' ELSE NEW.status END,NEW.ai,NEW.result,NEW.finished); END""")):
                db.execute(f"DROP TRIGGER IF EXISTS {name}")
                db.execute(f"CREATE TRIGGER {name} {body}")
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise
        if changed:  # rewrite the file so that no page keeps the old open text
            db.execute("VACUUM")
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()


def adopt_old_tasks():
    """Tasks from before projects existed: each folder becomes a project and its tasks become its history."""
    db = connection()
    for (name,) in db.execute("SELECT project FROM tasks WHERE project IS NOT NULL AND project_id IS NULL UNION "
                              "SELECT project FROM schedules WHERE project IS NOT NULL").fetchall():
        db.execute("INSERT OR IGNORE INTO projects(name,repo,created) VALUES(?,?,?)", (name, name, time.time()))
        found = db.execute("SELECT id FROM projects WHERE name=?", (name,)).fetchone()["id"]
        for kind, author, text, at in (("'request'", "origin", "prompt", "created"),
                                       ("CASE status WHEN 'done' THEN 'answer' WHEN 'failed' THEN 'failure' ELSE status END", "ai", "result", "finished")):
            db.execute(f"INSERT INTO history(project_id,task_id,kind,author,text,created) SELECT ?,id,{kind},{author},{text},{at} FROM tasks "
                       f"WHERE project=? AND project_id IS NULL AND {at} IS NOT NULL AND COALESCE({text},'')!='' ORDER BY id", (found, name))
        db.execute("UPDATE tasks SET project_id=? WHERE project=? AND project_id IS NULL", (found, name))


def readable(row):
    """Bytes in the database are always sealed text."""
    if not any(type(v) is bytes for v in row):
        return row
    return {k: vault.unseal(row[k]) if type(row[k]) is bytes else row[k] for k in row.keys()}


def sql(query, *args):
    with lock:
        return [readable(row) for row in connection().execute(query, args).fetchall()]


def insert(query, *args):
    """Run an INSERT and return the new id."""
    with lock:
        return connection().execute(query, args).lastrowid


def one(query, *args):
    rows = sql(query, *args)
    return rows[0] if rows else None


def setting(key, default=None):
    row = one("SELECT value FROM settings WHERE key=?", key)
    return row["value"] if row else default


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def hash_password(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()
