"""Which AIs can see pictures. An API AI proves it once: it must name the colour of a tiny picture."""
import base64
import struct
import time
import zlib

from core import Refused, person, sql

AGAIN = 600  # seconds before asking again an AI that did not answer
asked = {}  # (person, AI, model): when. Only avoids asking too often


def handed(via, vias):
    """Can a computer that offers `vias` give pictures to this program? Muse Code runs without the tools that would open them."""
    return "pictures" in vias and via in ("claude", "codex")


def unknown():
    """API AIs that did not prove it yet and were not asked a moment ago."""
    from orchestrator import ready_ais  # it needs this module too
    return [a for a in ready_ais(None) if a["via"] == "api" and a["sees"] is None and time.time() - asked.get((person(), a["name"], a["model"]), 0) > AGAIN]


def green():
    chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return base64.b64encode(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 64, 64, 8, 2, 0, 0, 0)) + chunk(
        b"IDAT", zlib.compress((b"\0" + bytes((0, 150, 0)) * 64) * 64)) + chunk(b"IEND", b"")).decode()


def learn():
    """Asks one AI not asked yet, only when the person has pictures. Called by the engine."""
    if not sql("SELECT 1 FROM files WHERE pictures>0 LIMIT 1"):
        return
    import api
    for a in unknown():
        asked[person(), a["name"], a["model"]] = time.time()
        try:
            said = api.ask_api(a["name"], "Which colour fills this picture: red, green or blue? Reply with one English word.", "simple", "Reply with one word.",
                               [("image/png", green())])[0]
            sees = "green" in said.lower() and "red" not in said.lower()
        except Refused as e:
            if e.code != "api_model":  # no credits, no answer: that says nothing about seeing
                continue
            sees = False
        sql("INSERT OR REPLACE INTO vision VALUES(?,?,?)", a["name"], a["model"], int(sees))
        return
