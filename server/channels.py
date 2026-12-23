"""Channels that post by themselves: what the owner creates and changes. posts.py does the daily work."""
import json
import re
import shutil
import time

import core
import networks
import studio
import video
from core import DAYS, Refused, insert, lock, one, sql
from posts import begin, find, folder, read, stop, working
from schedules import next_run
from script import LANGUAGES

MAX_CHANNELS = 20
FIELDS = ("name", "idea", "format", "language", "serial", "scenes", "kids", "frequency", "day", "hour", "accounts")


def check(d):
    text = lambda key, limit: isinstance(d.get(key), str) and 0 < len(d[key].strip()) <= limit
    if not text("name", 60) or not text("idea", 3000):
        raise Refused("channel_idea", "Give the channel a name and tell its idea.")
    if d.get("format") not in ("video", "drawing") or d.get("language") not in LANGUAGES or type(d.get("scenes")) is not int \
            or not 3 <= d["scenes"] <= 12 or not all(isinstance(d.get(k), bool) for k in ("serial", "kids")):
        raise Refused("bad_request", "Invalid format, language, scenes or options.")
    if d.get("frequency") not in ("daily", "weekly") or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(d.get("hour"))) \
            or (d["frequency"] == "weekly" and d.get("day") not in DAYS):
        raise Refused("bad_schedule", "Use daily or weekly, a time such as 08:30 and, for weekly, a weekday.")
    ids = d.get("accounts")
    if not isinstance(ids, list) or not all(type(i) is int for i in ids):
        raise Refused("bad_request", "Invalid accounts.")
    for i in ids:
        a = one("SELECT network FROM accounts WHERE id=?", i)
        if not a:
            raise Refused("bad_request", "Invalid accounts.")
        if d["format"] not in networks.FORMATS[a["network"]]:
            raise Refused("only_instagram", "Drawings can only be posted on Instagram.")
    s = studio.studio()
    if not s.get("image_model") or (d["format"] == "video" and not s.get("voice_model")):
        raise Refused("studio_missing", "First choose the services of pictures and voice in the studio.")
    if not video.ready():
        raise Refused("no_ffmpeg", "Install ffmpeg on the server: sudo apt install ffmpeg")


def save_channel(d):
    """Create or change a channel. Saving it is the owner's approval of every post it will make."""
    check(d)
    row = {**{k: d.get(k) for k in FIELDS}, "name": d["name"].strip(), "idea": d["idea"].strip(), "accounts": json.dumps(sorted(set(d["accounts"]))),
           "next": next_run(d["frequency"], d.get("day"), d["hour"])}
    with lock:
        if d.get("id") is None:
            if one("SELECT COUNT(*) n FROM channels")["n"] >= MAX_CHANNELS:
                raise Refused("queue_full", "There are too many channels.")
            return insert(f"INSERT INTO channels({','.join(row)},enabled,created) VALUES({','.join('?' * len(row))},0,?)", *row.values(), time.time())
        old = find(d["id"])
        if (old["idea"], old["format"], old["language"]) != (row["idea"], row["format"], row["language"]):
            row.update(story=None)  # planned again before the next post, from the new idea
        sql(f"UPDATE channels SET {','.join(k + '=?' for k in row)} WHERE id=?", *row.values(), old["id"])
        return old["id"]


def change_channel(channel_id, action):
    c = find(channel_id)
    with lock:
        if action == "pause":
            sql("UPDATE channels SET enabled=0 WHERE id=?", c["id"])
            stop(c["id"], "paused")
        elif action == "resume":
            if not c["accounts"]:
                raise Refused("no_account", "Choose at least one account for this channel.")
            sql("UPDATE channels SET enabled=1, next=? WHERE id=?", next_run(c["frequency"], c["day"], c["hour"]), c["id"])
        elif action in ("now", "trial"):
            if action == "now" and not c["accounts"]:
                raise Refused("no_account", "Choose at least one account for this channel.")
            if working(c["id"]):
                raise Refused("channel_busy", "This channel is already making a post.")
            begin(c, time.time(), action == "trial")
        elif action == "delete":
            if one("SELECT 1 FROM episodes WHERE channel=? AND stage='publish'", c["id"]):
                raise Refused("channel_busy", "This channel is publishing now. Try again in a few minutes.")
            stop(c["id"], "paused")
            sql("DELETE FROM episodes WHERE channel=?", c["id"])
            sql("DELETE FROM channels WHERE id=?", c["id"])
            shutil.rmtree(folder(c["id"]).parent, ignore_errors=True)
        else:
            raise Refused("bad_request", "Use pause, resume, now, trial or delete.")


def state():
    out = []
    for row in sql("SELECT * FROM channels ORDER BY name"):
        c = read(row)
        c["episodes"] = [dict(e, links=json.loads(e["links"]), script=None, title=title(e)) for e in sql(
            "SELECT * FROM episodes WHERE channel=? ORDER BY id DESC LIMIT 6", c["id"])]
        out.append(c)
    return {"list": out, "accounts": networks.list_accounts(), "studio": studio.studio(), "suggested": studio.SUGGESTED,
            "media": bool(core.setting("media_url")), "ffmpeg": video.ready()}


def title(e):
    if e["stage"] in ("plan", "write") or not e["script"]:
        return None
    try:
        s = json.loads(e["script"])
        return {"title": s["title"], "text": f"{s['caption']}\n\n{' '.join('#' + t for t in s['hashtags'])}".strip()}
    except (ValueError, LookupError, TypeError):
        return None  # a refused version


def file_of(episode_id):
    """The finished video or drawing, to watch on the page."""
    e = one("SELECT * FROM episodes WHERE id=? AND file IS NOT NULL", episode_id)
    file = e and folder(e["channel"], e["id"]) / e["file"]
    return file if file and file.exists() else None
