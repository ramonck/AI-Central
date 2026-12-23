"""Finds the owner's Skynet on their private network and connects this computer to it."""
import json
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from background import MAC
from install_text import say

TAILSCALE = ("/Applications/Tailscale.app/Contents/MacOS/Tailscale", "C:/Program Files/Tailscale/tailscale.exe", "/usr/local/bin/tailscale")


def hello(address, timeout=20):
    """Is there a Skynet at this address?"""
    try:
        with urllib.request.urlopen(address.rstrip("/") + "/api/hello", timeout=timeout) as f:
            said = json.loads(f.read(1000))
            return isinstance(said, dict) and "first" in said and "demo" in said and not said["demo"]
    except (OSError, ValueError):
        return False


def nearby():
    """Addresses of Skynet in the person's own Tailscale network. Only asks machines that are in it, and changes nothing."""
    program = shutil.which("tailscale") or next((p for p in TAILSCALE if Path(p).exists()), None)
    try:
        out = program and subprocess.run([program, "status", "--json"], capture_output=True, timeout=10, stdin=subprocess.DEVNULL).stdout
        peers = (json.loads(out or "{}").get("Peer") or {}).values()
        names = [p["DNSName"].rstrip(".") for p in peers if p.get("Online") and p.get("DNSName") and p.get("OS") not in ("iOS", "android")]
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return []
    names = sorted((n for n in names if re.fullmatch(r"[a-z0-9.-]+", n)), key=lambda n: (not n.startswith("skynet"), n))[:30]
    with ThreadPoolExecutor(10) as pool:
        return [f"https://{n}" for n, here in zip(names, pool.map(lambda n: hello(f"https://{n}", 5), names)) if here]


def post(server, route, data):
    request = urllib.request.Request(server.rstrip("/") + "/worker/" + route, json.dumps(data).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=20) as f:
        return json.load(f)


def pair(server, name):
    """(token, name) after the owner approves on the page. The secret `claim` never goes to the browser. Raises OSError when it does not work."""
    if not re.match(r"^https://|^http://127\.0\.0\.1(:|/|$)", server):
        raise OSError(say("https"))
    claim = secrets.token_urlsafe(32)
    try:
        code = post(server, "pair", {"name": name, "claim": claim})["code"]
    except (OSError, ValueError, KeyError):
        raise OSError(say("old_server")) from None
    if not re.fullmatch(r"[A-Z]{8}", str(code)):
        raise OSError(say("old_server"))
    print(say("approve", f"{code[:4]}-{code[4:]}", server), flush=True)
    webbrowser.open(f"{server.rstrip('/')}/#connect={code}")
    end = time.time() + 600
    while time.time() < end:
        time.sleep(2)
        try:
            answer = post(server, "paired", {"code": code, "claim": claim})
        except urllib.error.HTTPError:
            break
        except (OSError, ValueError):
            continue  # briefly offline
        if answer.get("token"):
            print(say("approved"))
            return answer["token"], answer["name"]
    raise OSError(say("not_approved"))


def problem(server, token):
    """Ask the server about a task that does not exist: this checks address and token without taking work."""
    if not re.match(r"^https://|^http://127\.0\.0\.1(:|/|$)", server):
        return say("https")
    request = urllib.request.Request(server.rstrip("/") + "/worker/beat", b'{"id": 0}',
                                     {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as f:
            json.load(f)
    except urllib.error.HTTPError as e:
        return say("rejected") if e.code == 401 else say("unreachable") + str(e)
    except (OSError, ValueError) as e:
        return say("certificates") if MAC and "CERTIFICATE_VERIFY_FAILED" in str(e) else say("unreachable") + str(e)
    return None
