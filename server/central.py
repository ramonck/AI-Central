#!/usr/bin/env python3
"""Skynet server: web interface, task queue, schedules and the cost-aware orchestrator.

Standard library only (Python 3.9+). Three ports, all bound to 127.0.0.1:
  8788  web interface and workers  -> publish inside your private network only
  8787  /mcp                       -> optional connector for an MCP assistant such as Muse
  8789  files being posted         -> optional, only for channels on Instagram
"""
import getpass
import os
import re
import secrets
import sys
import threading
import time
from http.server import ThreadingHTTPServer

import github
import optimize
import parallel
import posts
from api import start_api
from core import VALID_NAME, decrypted_copy, digest, hash_password, open_db, setting, sql
from media import MediaHandler
from orchestrator import reassess
from providers import PRESETS, chat_url, preset_url
from routes import ConnectorHandler, WebHandler
from schedules import run_schedules
from spec import advance, request
from tasks import housekeeping
from vault import VaultError

CONNECTOR_PORT = int(os.environ.get("SKYNET_CONNECTOR_PORT", 8787))
WEB_PORT = int(os.environ.get("SKYNET_WEB_PORT", 8788))
MEDIA_PORT = int(os.environ.get("SKYNET_MEDIA_PORT", 8789))


def engine():
    while True:
        try:
            housekeeping()
            run_schedules(request)
            advance()
            optimize.advance()
            parallel.advance()
            reassess()
            start_api()
        except Exception as e:
            print(f"engine: {type(e).__name__}", file=sys.stderr, flush=True)
        time.sleep(3)


USAGE = "Usage: skynet password | token computer NAME | token connector NAME | revoke NAME | provider NAME [URL] | cap DOLLARS | decrypt NEW_FILE"


def ask_secret(question):
    return getpass.getpass(question) if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n")


def main():
    cmd = sys.argv[1:]
    try:
        open_db(unlock=not cmd or cmd[0] == "decrypt")
    except VaultError as e:
        sys.exit(str(e))
    if not cmd:
        if not setting("password"):
            sys.exit("Set the web password first: central.py password")
        for port, handler in ((CONNECTOR_PORT, ConnectorHandler), (WEB_PORT, WebHandler), (MEDIA_PORT, MediaHandler)):
            server = ThreadingHTTPServer(("127.0.0.1", port), handler)
            server.daemon_threads = True
            threading.Thread(target=server.serve_forever).start()
        for loop in (engine, github.loop, posts.engine):
            threading.Thread(target=loop, daemon=True).start()  # apart, because files and videos take minutes
        print("Skynet is running.", flush=True)
    elif cmd == ["password"]:
        password = ask_secret("Web password (at least 12 characters): ")
        if len(password) < 12:
            sys.exit("Use at least 12 characters.")
        salt = secrets.token_hex(16)
        sql("INSERT OR REPLACE INTO settings VALUES('password',?)", f"{salt}:{hash_password(password, salt)}")
        print("Password saved.")
    elif len(cmd) in (2, 3) and cmd[0] == "provider" and VALID_NAME.match(cmd[1]):
        url = chat_url(cmd[2]) if len(cmd) == 3 else preset_url(cmd[1])
        if not url or not re.match(r"https://|http://(127\.0\.0\.1|localhost)[:/]", url):
            sys.exit("Give the https:// address of its chat completions endpoint. Built in: " + ", ".join(PRESETS))
        key = ask_secret(f"Key for {cmd[1]} (hidden; empty if it needs none): ").strip()
        sql("INSERT OR REPLACE INTO providers VALUES(?,?,?)", cmd[1], url, key)
        print("Provider saved. Add its AIs in the web interface.")
    elif len(cmd) == 2 and cmd[0] == "cap" and re.fullmatch(r"\d{1,4}(\.\d{1,2})?", cmd[1]):
        sql("INSERT OR REPLACE INTO settings VALUES('cap',?)", cmd[1])
        print(f"Monthly pay-per-use cap: US$ {cmd[1]}")
    elif len(cmd) == 3 and cmd[0] == "token" and cmd[1] in ("connector", "computer") and VALID_NAME.match(cmd[2]):
        token = secrets.token_urlsafe(32)
        sql("INSERT OR REPLACE INTO tokens VALUES(?,?,?)", cmd[2], cmd[1], digest(token))
        print(f"Token for {cmd[2]} (shown once; any earlier token with this name stopped working):\n{token}")
    elif len(cmd) == 2 and cmd[0] == "decrypt":
        try:
            decrypted_copy(cmd[1])
        except OSError as e:
            sys.exit(f"Could not create the file: {e.strerror}. Choose a new name.")
        print("Saved. Anyone who opens that file can read everything: delete it when you are done.")
    elif len(cmd) == 2 and cmd[0] == "revoke":
        sql("DELETE FROM tokens WHERE name=?", cmd[1])
        sql("DELETE FROM computers WHERE name=?", cmd[1])
        sql("DELETE FROM providers WHERE name=?", cmd[1])
        print(f"{cmd[1]} no longer has access.")
    else:
        sys.exit(USAGE)


if __name__ == "__main__":
    main()
