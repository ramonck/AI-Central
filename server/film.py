"""The real video of a creation: from the approved script to a vertical MP4 with pictures, voice and subtitles (flow in creation.py)."""
import json
import shutil
import time

import core
import studio
import video
from core import Refused, one, sql
from providers import ApiError
from script import SAFE, Bad, look_prompt, people, read_json, words

PAUSE = 60  # seconds before trying a service that failed again
MAX_SAID = 2200  # characters: about 2 and a half minutes, under the limit of video.py
ASK = f"""Write the script of the video following the spec: a vertical video of narrated pictures that move slowly, with subtitles. Between 3 and 12 scenes. \
Unless the owner asked for another length, narrate 70 to 120 words in total, in the language of the request. The first sentence must hook; the last must close the idea.
{SAFE}
"show" describes the picture for an image generator, in English, with no written words in it. "who" lists the characters in it by their exact name. "look" and "style" are in English.
{{alone}} Reply only with JSON:
{{{{"style":"one fixed visual style","characters":[{{{{"name":"","look":"age, body, face, hair, clothes and colors, always the same"}}}}],"scenes":[{{{{"say":"narration, up to 350 characters","show":"picture","who":[]}}}}]}}}}"""


def ready():
    s = studio.studio()
    return bool(s.get("image_model") and s.get("voice_model") and video.ready())


def read(text):
    """The script of the video, or Bad saying what to fix."""
    data = read_json(text)
    cast = people(data.get("characters") or [])
    known, scenes, rows = {p["name"].lower(): p["name"] for p in cast}, [], data.get("scenes")
    if not isinstance(rows, list) or not 3 <= len(rows) <= 12 or not all(isinstance(s, dict) for s in rows):
        raise Bad("There must be 3 to 12 scenes.")
    for s in rows:
        who = s.get("who") or []
        if not isinstance(who, list) or any(str(w).lower() not in known for w in who):
            raise Bad("'who' must list only names of 'characters'.")
        scenes.append({"say": words(s, "say", 400), "show": words(s, "show", 900), "who": [known[str(w).lower()] for w in who][:4]})
    if sum(len(s["say"]) for s in scenes) > MAX_SAID:
        raise Bad(f"The narration is too long. Limit: {MAX_SAID} characters in total.")
    return {"style": words(data, "style", 500), "characters": cast, "scenes": scenes}


def folder(creation_id):
    path = core.home() / "creations" / str(int(creation_id))
    path.mkdir(parents=True, exist_ok=True)
    return path


def forget(creation_id):
    """Erase the files: the project was deleted, or a new script replaces the old video."""
    shutil.rmtree(core.home() / "creations" / str(int(creation_id)), ignore_errors=True)


def file_of(creation_id):
    path = core.home() / "creations" / str(int(creation_id)) / "post.mp4"
    return path if path.exists() else None


def going(c):
    return one("SELECT 1 FROM creations WHERE id=? AND status='running' AND stage='film'", c["id"])


def spend(c, cost):
    sql("UPDATE creations SET cost=cost+? WHERE id=?", cost, c["id"])


def make(c):
    """The report of the finished video, or None when it was cancelled. Files already made are kept, so nothing is paid twice."""
    script, place = json.loads(c["result"]), folder(c["id"])
    cast = {p["name"]: (i, p["look"]) for i, p in enumerate(script["characters"])}

    def picture(name, prompt, references=()):
        file = place / name
        if not file.exists():
            made, cost = studio.make_image(f"{prompt}\nStyle: {script['style']}", references)
            spend(c, cost)
            file.write_bytes(made)
        return file.read_bytes()

    wrong = place / "problems.txt"  # what was wrong with the first pictures
    for i, s in enumerate(script["scenes"]):
        if not going(c):
            return None
        faces = [picture(f"who{cast[w][0]}.img", f"Character reference, full body, plain light background, no text. {cast[w][1]}") for w in s["who"]]
        picture(f"{i}.img", f"{s['show']}\n" + " ".join(f"{w}: {cast[w][1]}" for w in s["who"]) + "\nVertical picture, no text or letters."
                + (" Keep the characters exactly as in the reference pictures." if faces else "")
                + (f"\nAvoid these problems of an earlier version: {wrong.read_text('utf-8')}" if wrong.exists() else ""), faces)
        if not (place / f"{i}.wav").exists():
            sound, cost = studio.make_voice(s["say"])
            spend(c, cost)
            (place / f"{i}.wav").write_bytes(sound)
    looked, problems = bool(studio.studio().get("eye")), ""
    if looked:
        problems, cost = studio.look(look_prompt(script), video.contact_sheet(place, len(script["scenes"])))
        spend(c, cost)
        if problems and not wrong.exists():
            for i in range(len(script["scenes"])):
                (place / f"{i}.img").unlink()
            wrong.write_text(problems, "utf-8")
            return make(c)
    video.build_video(place, [s["say"] for s in script["scenes"]])
    for f in place.iterdir():  # keep only the finished file
        if f.name != "post.mp4":
            f.unlink()
    return {"passed": [], "failed": [], "errors": [], "findings": [], "pictures": not problems if looked else None, "problems": problems}


def work(put, again, finish, find):
    """One pass for one person: make the oldest video waiting. The arguments are the functions of creation.py that move the flow."""
    row = one("SELECT id FROM creations WHERE status='running' AND stage='film' AND ((tries=0 AND wait IS NULL) OR updated<?) ORDER BY updated LIMIT 1",
              time.time() - PAUSE)
    if not row:
        return
    c = find(row["id"])
    try:
        report = make(c)
    except Refused as e:
        if not going(c):
            return
        if e.code == "bad_video":  # a picture or a voice came broken: make them again
            forget(c["id"])
            again(find(c["id"]), str(e))
        else:  # cap reached, service or ffmpeg missing: wait and say why
            put(c, wait=json.dumps({"code": e.code, "error": str(e)}))
        return
    except ApiError as e:
        with core.lock:
            if going(c):
                again(find(c["id"]), f"The service of pictures and voice failed: {e}.")
        return
    with core.lock:
        if report and going(c):
            put(c, report=json.dumps(report))
            finish(find(c["id"]))
        elif not going(c):
            forget(c["id"])


def evals(report):
    """What was proved about the file itself."""
    return [{"id": "film", "how": "test", "text": "", "ok": True},
            {"id": "pictures", "how": "review", "text": report["problems"], "ok": report["pictures"]}]
