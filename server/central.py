#!/usr/bin/env python3
"""Skynet server: web interface, task queue, schedules and the cost-aware orchestrator.

Standard library only (Python 3.9+). Three ports, all bound to 127.0.0.1:
  8788  web interface and workers  -> publish inside your private network only
  8787  /mcp                       -> optional connector for an MCP assistant such as Muse
  8789  files being posted         -> optional, only for channels on Instagram
"""
import getpass
import os
import queue
import re
import sqlite3
import sys
import threading
from http.server import ThreadingHTTPServer

import creation
import extras
import optimize
import parallel
import people
import places
import posts
import push
import rates
import sharing
import shelf
import vision
from api import start_api
from core import Gone, LOCAL, Refused, SECRET, VALID_NAME, acting, connection, is_open, lock, sql
from media import MediaHandler
from orchestrator import reassess
from providers import PRESETS, chat_url, preset_url
from routes import ConnectorHandler, WebHandler
from schedules import run_schedules
from spec import advance, request
from tasks import housekeeping
from vault import VaultError, unseal

CONNECTOR_PORT = int(os.environ.get("SKYNET_CONNECTOR_PORT", 8787))
WEB_PORT = int(os.environ.get("SKYNET_WEB_PORT", 8788))
MEDIA_PORT = int(os.environ.get("SKYNET_MEDIA_PORT", 8789))


def engine():
    """One pass for one person."""
    housekeeping()
    run_schedules(request)
    advance()
    optimize.advance()
    parallel.advance()
    creation.advance()
    sharing.deliver()
    reassess()
    vision.learn()
    start_api()


LOOPS = (engine, extras.gather, extras.work, places.work, shelf.keep, posts.engine, push.engine, creation.make_films)  # one pass of each, for each person, every 3 seconds
READY = 2  # threads that stay; more start while tasks, files or videos keep these busy, so nobody waits for another's work


def supervise(stop=None):
    """Runs the loops of everyone, including who joins later, in as few threads as possible: an idle person costs none."""
    stop, jobs, going, threads = stop or threading.Event(), queue.SimpleQueue(), set(), []

    def work():
        while job := jobs.get():
            loop, who = job
            again = False
            try:
                if is_open(who):
                    with acting(who):
                        again = loop()
            except Gone:  # the account was removed
                pass
            except Exception as e:
                print(f"{loop.__name__}: {type(e).__name__}", file=sys.stderr, flush=True)
            if again:
                jobs.put(job)
            else:
                going.discard(job)
            with lock:
                if len(threads) > READY and jobs.empty() and threading.current_thread() in threads:
                    return threads.remove(threading.current_thread())

    def hire():
        t = threading.Thread(target=work, daemon=True)
        t.start()
        with lock:
            threads.append(t)

    for _ in range(READY):
        hire()
    while not stop.is_set():
        try:  # trouble here must never stop everyone's work
            for job in [(loop, who) for who in people.everyone() for loop in LOOPS]:
                if job not in going:  # the last pass may still be working
                    going.add(job)
                    jobs.put(job)
            for _ in range(3):
                stop.wait(1)
                if not jobs.empty():  # everyone is busy
                    hire()
        except Exception as e:
            print(f"supervise: {type(e).__name__}", file=sys.stderr, flush=True)
            stop.wait(3)
    for _ in list(threads):
        jobs.put(None)


def decrypted_copy(path):
    """The way back: a copy of the database in the open, which versions without encryption can also use."""
    os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    copy = sqlite3.connect(path, isolation_level=None)
    try:
        with lock:
            connection().backup(copy)
        copy.create_function("unseal", 1, lambda v: unseal(v) if type(v) is bytes else v)
        for (name,) in copy.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall():
            copy.execute(f"DROP TRIGGER {name}")
        for table, columns in SECRET.items():
            copy.execute(f"UPDATE {table} SET " + ",".join(f"{c}=unseal({c})" for c in columns))
        copy.execute("DELETE FROM settings WHERE key='key_check'")
        copy.execute("VACUUM")
    finally:
        copy.close()


USAGE = ("Usage: skynet people | [as PERSON] password | token computer NAME | token connector NAME | revoke NAME | provider NAME [URL] | "
         "cap DOLLARS | decrypt NEW_FILE. Without `as`, it is for who installed the server.")


def ask_secret(question):
    return getpass.getpass(question) if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n")


def main():
    cmd, name = sys.argv[1:], None
    if len(cmd) > 2 and cmd[0] == "as":
        name, cmd = cmd[1], cmd[2:]
    try:
        people.start(unlock=not cmd or cmd[0] == "decrypt")
    except VaultError as e:
        sys.exit(str(e))
    if not cmd:
        return serve()
    p = people.by_name(name) if name else people.find(1)
    if not p:
        sys.exit("Nobody here has that name. See: skynet people")
    try:
        with acting(p["id"]):
            command(cmd)
    except Refused as e:
        sys.exit(str(e))


def serve():
    if not LOCAL and not people.find(1)["password"]:
        sys.exit("Set the web password first: central.py password")
    ports = ((WEB_PORT, WebHandler), (CONNECTOR_PORT, ConnectorHandler), (MEDIA_PORT, MediaHandler))
    for port, handler in ports[:1] if LOCAL else ports:
        server = ThreadingHTTPServer(("127.0.0.1", port), handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever).start()
    threading.Thread(target=supervise, daemon=True).start()
    threading.Thread(target=rates.keep_updated, daemon=True).start()
    print("Skynet is running.", flush=True)


def command(cmd):
    if cmd == ["people"]:
        for p in map(people.find, people.everyone()):
            print(f"{p['id']}. {p['name'] or '(chooses a name at the first sign-in)'}")
    elif cmd == ["door"] and LOCAL:
        print(people.door())
    elif cmd == ["password"]:
        people.set_password(people.person(), ask_secret("Web password (at least 12 characters): "))
        print("Password saved.")
    elif len(cmd) in (2, 3) and cmd[0] == "provider" and VALID_NAME.match(cmd[1]):
        url = chat_url(cmd[2]) if len(cmd) == 3 else preset_url(cmd[1])
        if not url or not re.match(r"https://|http://(127\.0\.0\.1|localhost)[:/]", url):
            sys.exit("Give the https:// address of its chat completions endpoint. Built in: " + ", ".join(PRESETS))
        key = ask_secret(f"Key for {cmd[1]} (hidden; empty if it needs none): ").strip()
        sql("INSERT OR REPLACE INTO providers VALUES(?,?,?)", cmd[1], url, key)
        print("Provider saved. Add its AIs in the web interface.")
    elif len(cmd) == 2 and cmd[0] == "cap" and re.fullmatch(r"\d{1,4}(\.\d{1,2})?", cmd[1]):
        people.set_cap(float(cmd[1]))
        print(f"Monthly pay-per-use cap: US$ {cmd[1]}")
    elif len(cmd) == 3 and cmd[0] == "token":
        token = people.new_token(cmd[2], cmd[1])
        print(f"Token for {cmd[2]} (shown once; any earlier token with this name stopped working):\n{token}")
    elif len(cmd) == 2 and cmd[0] == "decrypt":
        try:
            decrypted_copy(cmd[1])
        except OSError as e:
            sys.exit(f"Could not create the file: {e.strerror}. Choose a new name.")
        print("Saved. Anyone who opens that file can read everything: delete it when you are done.")
    elif len(cmd) == 2 and cmd[0] == "revoke":
        people.remove_token(cmd[1])
        sql("DELETE FROM providers WHERE name=?", cmd[1])
        print(f"{cmd[1]} no longer has access.")
    else:
        sys.exit(USAGE)


if __name__ == "__main__":
    main()
