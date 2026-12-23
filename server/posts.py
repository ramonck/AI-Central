"""The posts of the channels: each goes plan > write > make > publish > done, with no approval from the owner."""
import json
import re
import shutil
import sys
import time

import core
import networks
import studio
import video
from core import Refused, insert, lock, one, sql
from fetch import Uncertain
from providers import ApiError
from schedules import next_run
from script import Bad, criteria, look_prompt, plan_prompt, read_plan, read_script, script_prompt
from tasks import cancel_task, create_task

AHEAD = 3600  # start this long before the hour of the post
TRIES = 3  # versions of a script before giving up for the day
LATE = 6 * 3600  # a post that is not ready this long after its hour is dropped
KEEP_FILES = 30 * 86400
STAGES = ("plan", "write", "make", "publish")


def read(row):
    return dict(row, characters=json.loads(row["characters"] or "[]"), accounts=json.loads(row["accounts"] or "[]"))


def find(channel_id):
    row = one("SELECT * FROM channels WHERE id=?", channel_id) if type(channel_id) is int else None
    if not row:
        raise Refused("no_such_channel", "Channel not found.")
    return read(row)


def folder(channel_id, episode_id=None):
    path = core.DB_PATH.parent / "channels" / str(int(channel_id)) / (str(int(episode_id)) if episode_id else "characters")
    path.mkdir(parents=True, exist_ok=True)
    return path


def working(channel_id):
    return one(f"SELECT * FROM episodes WHERE channel=? AND stage IN {STAGES}", channel_id)


def stop(channel_id, problem):
    """Drop the post in progress, unless it is already going out."""
    e = one("SELECT * FROM episodes WHERE channel=? AND (stage IN ('plan','write','make') OR stage='publish' AND links='{}')", channel_id)
    if e:
        sql("UPDATE episodes SET stage='failed', problem=?, finished=? WHERE id=?", problem, time.time(), e["id"])
        if e["task"]:
            cancel_task(e["task"])


def begin(c, due, trial=False):
    number = one("SELECT COALESCE(MAX(number),0) n FROM episodes WHERE channel=? AND stage='done' AND trial=0", c["id"])["n"] + 1
    insert("INSERT INTO episodes(channel,number,trial,due,stage,links,created) VALUES(?,?,?,?,?,'{}',?)",
           c["id"], number, int(trial), due, "write" if c["story"] else "plan", time.time())


def past(c, limit):
    """Scripts of the latest published posts, oldest first."""
    rows = sql("SELECT number, script FROM episodes WHERE channel=? AND trial=0 AND stage='done' ORDER BY id DESC LIMIT ?", c["id"], limit)
    return [dict(json.loads(r["script"]), number=r["number"]) for r in reversed(rows)]


def give_up(e, problem):
    sql(f"UPDATE episodes SET stage='failed', problem=?, finished=? WHERE id=? AND stage IN {STAGES}", str(problem)[:500], time.time(), e["id"])
    tidy(e)


def tidy(e):
    """Keep only the finished file."""
    for f in folder(e["channel"], e["id"]).iterdir():
        if not f.name.startswith("post."):
            f.unlink()


def write(c, e):
    """Stages plan and write: a normal task, so any connected AI can do it and the quality check applies."""
    planning = e["stage"] == "plan"
    old = past(c, 60)
    told = [f"{p['number']}. {p['title']}: {p['summary']}" for p in old]
    recent = [x.split(": ")[0] for x in told[-32:-12]] + told[-12:]  # titles are enough for the older ones
    if not e["task"]:
        prompt = plan_prompt(c) if planning else script_prompt(c, e["number"], recent, e["notes"], e["script"])
        rules = "The plan must follow the owner's idea, be original and be usable for many posts." if planning else criteria(c, recent)
        task, _ = create_task(prompt, level="medium", origin="channel", criteria=rules)
        return sql("UPDATE episodes SET task=? WHERE id=?", task, e["id"])
    t = one("SELECT * FROM tasks WHERE id=?", e["task"])
    if t and t["status"] in ("queued", "running"):
        return
    answer, problem = (t["result"] or "") if t else "", None
    if not t or t["status"] != "done":
        problem = "The AI did not finish." if not t else (t["result"] or "The AI did not finish.")[:300]
    elif t["verify"] not in ("ok", "fixed"):
        problem = t["notes"] or "The quality check could not approve it."
    else:
        try:
            result = read_plan(answer) if planning else read_script(answer, c, old)
        except Bad as x:
            problem = str(x)
    sql("UPDATE episodes SET cost=cost+?, task=NULL WHERE id=?", t["cost"] or 0 if t else 0, e["id"])
    if problem:
        if e["tries"] + 1 >= TRIES:
            return give_up(e, problem)
        return sql("UPDATE episodes SET tries=tries+1, notes=?, script=? WHERE id=?", problem, answer[:12_000], e["id"])
    if planning:
        sql("UPDATE channels SET story=?, style=?, characters=? WHERE id=?", result["story"], result["style"], json.dumps(result["characters"]), c["id"])
        shutil.rmtree(folder(c["id"]), ignore_errors=True)  # portraits of the previous plan
        return sql("UPDATE episodes SET stage='write', tries=0, notes=NULL, script=NULL WHERE id=?", e["id"])
    sql("UPDATE episodes SET stage='make', tries=0, notes=NULL, script=? WHERE id=?", json.dumps(result), e["id"])


def spend(e, cost):
    sql("UPDATE episodes SET cost=cost+? WHERE id=?", cost, e["id"])


def portrait(c, e, person):
    """One reference picture per character, made once and sent with every scene."""
    name = re.sub(r"\W", "_", person["name"].lower())[:40]
    file = folder(c["id"]) / f"{name}.img"
    if not file.exists():
        picture, cost = studio.make_image(f"Character reference, full body, plain light background, no text. {person['look']}\nStyle: {c['style']}")
        spend(e, cost)
        file.write_bytes(picture)
    return file.read_bytes()


def make(c, e):
    """Pictures, voice and video. Files already made are kept, so a restart never pays twice."""
    script, place = json.loads(e["script"]), folder(c["id"], e["id"])
    cast = {p["name"]: p for p in c["characters"] + script["new_characters"]}
    for i, scene in enumerate(script["scenes"]):
        if not still(e):
            return
        file = place / f"{i}.img"
        if not file.exists():
            faces = [portrait(c, e, cast[w]) for w in scene["who"]]
            looks = " ".join(f"{w}: {cast[w]['look']}" for w in scene["who"])
            fix = f"\nAvoid these problems of an earlier version: {e['notes']}" if e["notes"] else ""
            picture, cost = studio.make_image(
                f"{scene['show']}\n{looks}\nStyle: {c['style']}\nVertical picture, no text or letters."
                + (" Keep the characters exactly as in the reference pictures." if faces else "") + fix,
                faces, "9:16" if c["format"] == "video" else "4:5")
            spend(e, cost)
            file.write_bytes(picture)
        voice = place / f"{i}.wav"
        if c["format"] == "video" and not voice.exists():
            sound, cost = studio.make_voice(scene["say"])
            spend(e, cost)
            voice.write_bytes(sound)
    problems = ""
    if studio.studio().get("eye"):
        problems, cost = studio.look(look_prompt(script), video.contact_sheet(place, len(script["scenes"])))
        spend(e, cost)
    if problems:
        if e["remakes"]:
            return give_up(e, problems)
        for f in place.glob("*.img"):
            f.unlink()
        return sql("UPDATE episodes SET remakes=1, notes=? WHERE id=?", problems, e["id"])
    file = video.build_video(place, [s["say"] for s in script["scenes"]]) if c["format"] == "video" else video.build_drawing(place)
    with lock:
        if not still(e):
            return
        sql("UPDATE episodes SET file=?, unseen=?, stage=? WHERE id=?", file, int(not studio.studio().get("eye")), "done" if e["trial"] else "publish", e["id"])
        if e["trial"]:
            sql("UPDATE episodes SET finished=? WHERE id=?", time.time(), e["id"])
        else:
            sql("UPDATE channels SET characters=? WHERE id=?", json.dumps(c["characters"] + script["new_characters"]), c["id"])
    tidy(e)


def still(e):
    return one("SELECT 1 FROM episodes WHERE id=? AND stage=?", e["id"], e["stage"])


def publish(c, e):
    """Each account once. A post whose answer was lost is marked unknown and never repeated."""
    links, script = json.loads(e["links"]), json.loads(e["script"])
    save = lambda: sql("UPDATE episodes SET links=? WHERE id=?", json.dumps(links), e["id"])
    waiting = False
    for account in map(str, c["accounts"]):
        done = links.get(account, {"state": "new", "tries": 0})
        if done["state"] == "sending":  # the server stopped in the middle
            links[account] = {"state": "unknown"}
        elif done["state"] == "new":
            with lock:
                if not still(e):  # paused at the last moment
                    return
                links[account] = {"state": "sending"}
                save()
            try:
                links[account] = networks.publish(int(account), script, folder(c["id"], e["id"]) / e["file"], bool(c["kids"]))
            except networks.NotSent as x:
                tries = done["tries"] + 1
                links[account] = {"state": "new" if tries < 3 else "failed", "tries": tries, "problem": str(x)}
                waiting = waiting or tries < 3
            except Uncertain:
                links[account] = {"state": "unknown"}
        save()
    if waiting:
        return sql("UPDATE episodes SET retry=? WHERE id=?", time.time() + 600, e["id"])
    failed = [x for x in links.values() if x["state"] == "failed"]
    if failed and len(failed) == len(links):
        return give_up(e, failed[0]["problem"])
    sql("UPDATE episodes SET stage='done', finished=? WHERE id=?", time.time(), e["id"])


def run_channels():
    """One pass: start what is due and move each post one step."""
    now = time.time()
    for row in sql("SELECT * FROM channels WHERE enabled=1 AND next-?<=?", AHEAD, now):
        with lock:
            due = row["next"] if row["next"] > now - AHEAD else now  # after downtime, a single post
            sql("UPDATE channels SET next=? WHERE id=?", next_run(row["frequency"], row["day"], row["hour"], max(row["next"], now)), row["id"])
            if not working(row["id"]):
                begin(read(row), due)
    for e in sql(f"SELECT * FROM episodes WHERE stage IN {STAGES} AND retry<=? ORDER BY id", now):
        c = find(e["channel"])
        if e["stage"] == "publish":
            if e["due"] <= now:
                publish(c, e)
            continue
        if now > e["due"] + LATE:
            give_up(e, "It was not ready in time.")
            if e["task"]:
                cancel_task(e["task"])
            continue
        try:
            make(c, e) if e["stage"] == "make" else write(c, e)
        except Refused as x:  # needs the owner: cap reached, no AI, no ffmpeg
            give_up(e, x)
        except ApiError as x:
            if e["tries"] + 1 >= TRIES:
                give_up(e, x)
            else:
                sql("UPDATE episodes SET tries=tries+1, retry=? WHERE id=?", now + 300, e["id"])


def clean():
    for e in sql("SELECT * FROM episodes WHERE file IS NOT NULL AND finished<?", time.time() - KEEP_FILES):
        shutil.rmtree(folder(e["channel"], e["id"]), ignore_errors=True)
        sql("UPDATE episodes SET file=NULL WHERE id=?", e["id"])


def engine():
    renewed = 0
    while True:
        try:
            run_channels()
            if time.time() - renewed > 86400:
                renewed = time.time()
                networks.keep_alive()
                clean()
        except Exception as x:
            print(f"channels: {type(x).__name__}", file=sys.stderr, flush=True)
        time.sleep(4)
