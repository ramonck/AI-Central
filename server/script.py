"""What a channel asks the AIs and what it accepts back: the channel plan, the daily script and its criteria. No network, no database."""
import json
import re
from difflib import SequenceMatcher

LANGUAGES = {"pt": "Brazilian Portuguese", "en": "English", "es": "Spanish"}
MAX_CHARACTERS = 12
SAFE = ("Everything must be original: no existing characters, brands, songs or real people. No invented facts presented as true, "
        "no health, legal or money advice, nothing violent, sexual or hateful.")


class Bad(ValueError):
    """The AI's answer cannot be used. The text says what to fix and goes back to the AI."""


def read_json(text):
    start, end = text.find("{"), text.rfind("}")
    try:
        data = json.loads(text[start:end + 1])
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise Bad("The answer was not valid JSON.")
    return data


def words(data, key, limit, required=True):
    value = data.get(key)
    if value is None and not required:
        return ""
    if not isinstance(value, str) or (required and not value.strip()):
        raise Bad(f"'{key}' is missing.")
    value = re.sub(r"[\x00-\x08\x0b-\x1f]", " ", value).strip()
    if len(value) > limit:
        raise Bad(f"'{key}' has {len(value)} characters; the limit is {limit}.")
    return value


def people(rows):
    if not isinstance(rows, list) or len(rows) > MAX_CHARACTERS or not all(isinstance(p, dict) for p in rows):
        raise Bad("The characters must be a list of objects.")
    return [{"name": words(p, "name", 60), "look": words(p, "look", 600)} for p in rows]


def plan_prompt(channel):
    return f"""Plan a social media channel that will post one {'short vertical video' if channel['format'] == 'video' else 'drawing'} per day.
OWNER'S IDEA (follow it; it wins over everything else):
{channel['idea']}

Write in {LANGUAGES[channel['language']]}, except "look" and "style", which are for an image generator and must be in English.
{SAFE}
If the idea has characters, keep them. If it needs characters and has none, create them. If it needs none, use an empty list.
Reply only with JSON:
{{"story":"premise, tone and where it can go, up to 1200 characters","style":"one fixed visual style, up to 300 characters","characters":[{{"name":"","look":"age, body, face, hair, clothes and colors, always the same, up to 500 characters"}}]}}"""


def read_plan(text):
    data = read_json(text)
    return {"story": words(data, "story", 2000), "style": words(data, "style", 500), "characters": people(data.get("characters") or [])}


def about(channel):
    cast = "\n".join(f"- {c['name']}: {c['look']}" for c in channel["characters"]) or "none"
    return f"IDEA OF THE OWNER:\n{channel['idea']}\n\nSTORY:\n{channel['story']}\n\nCHARACTERS:\n{cast}"


def script_prompt(channel, number, past, notes=None, before=None):
    """past: summaries of the latest posts, oldest first."""
    video = channel["format"] == "video"
    follow = ("Continue the story from the last post, and make this one understandable alone." if channel["serial"]
              else "This post stands alone: use a subject different from all earlier ones.")
    shape = (f"{channel['scenes']} scenes. Narrate {channel['scenes'] * 12} to {channel['scenes'] * 18} words in total. The first sentence must hook; the last must close the idea."
             if video else "Exactly 1 scene, with \"say\" empty.")
    text = f"""Write post number {number} of this channel, in {LANGUAGES[channel['language']]}.
{about(channel)}

EARLIER POSTS:
{chr(10).join(past) or 'none, this is the first'}

{follow} Do not repeat an earlier situation, structure or ending.
{shape}
{SAFE}{' It is made for children.' if channel['kids'] else ''}
"show" describes the picture for an image generator, in English, with no written words in it. "who" lists the characters in it by their exact name.
Reply only with JSON:
{{"title":"up to 90 characters","caption":"up to 600 characters, no hashtags","hashtags":["up to 5"],"summary":"what happens, up to 300 characters","new_characters":[{{"name":"","look":"in English"}}],"scenes":[{{"say":"narration","show":"picture","who":[]}}]}}"""
    if notes:
        text += f"\n\nYOUR LAST VERSION WAS REFUSED. Fix this and send the whole JSON again:\n{notes[:2000]}\n\nLAST VERSION:\n{(before or '')[:6000]}"
    return text


def read_script(text, channel, past_scripts):
    """The script, checked by rules that cost nothing. Raises Bad."""
    data = read_json(text)
    tags = data.get("hashtags") or []
    if not isinstance(tags, list):
        raise Bad("'hashtags' must be a list.")
    tags = [re.sub(r"\W", "", str(t)) for t in tags]
    known = {c["name"].lower(): c["name"] for c in channel["characters"]}
    new = [p for p in people(data.get("new_characters") or []) if p["name"].lower() not in known]
    if len(known) + len(new) > MAX_CHARACTERS:
        raise Bad(f"The channel can have at most {MAX_CHARACTERS} characters. Use the existing ones.")
    known.update({p["name"].lower(): p["name"] for p in new})
    video = channel["format"] == "video"
    rows, wanted = data.get("scenes"), channel["scenes"] if video else 1
    if not isinstance(rows, list) or not all(isinstance(s, dict) for s in rows) or len(rows) != wanted:
        raise Bad(f"There must be exactly {wanted} scenes.")
    scenes = []
    for s in rows:
        who = [str(w).lower() for w in s.get("who") or []] if isinstance(s.get("who") or [], list) else ["?"]
        unknown = [w for w in who if w not in known]
        if unknown:
            raise Bad(f"Unknown characters in 'who': {', '.join(unknown)[:200]}. List new ones in 'new_characters'.")
        scenes.append({"say": words(s, "say", 400) if video else "", "show": words(s, "show", 900), "who": [known[w] for w in who][:4]})
    script = {"title": words(data, "title", 100).replace("<", "").replace(">", ""), "caption": words(data, "caption", 1500),
              "hashtags": [t for t in tags if t][:5], "summary": words(data, "summary", 600), "new_characters": new, "scenes": scenes}
    for old in past_scripts:
        if script["title"].lower() == old["title"].lower() or SequenceMatcher(None, told(script), told(old), False).ratio() > 0.75:
            raise Bad(f"It is almost the same as an earlier post: {old['title']}. Write something different.")
    return script


def told(script):
    return " ".join([s["say"] or s["show"] for s in script["scenes"]] + [script["summary"]]).lower().split()[:600]


def criteria(channel, past):
    """What the quality check must verify, since nobody else reads the post before it goes public. The request already has the rest."""
    return f"""This post goes public by itself and nobody else will read it. The work must stay pure JSON, in the format asked.
Refuse it if it leaves the owner's idea, contradicts or repeats an earlier post, is confusing or poorly written in {LANGUAGES[channel['language']]}, states as true something false or that you cannot confirm, or breaks this rule: {SAFE}{' It must suit children.' if channel['kids'] else ''}
EARLIER POSTS:
{chr(10).join(past[-12:]) or 'none'}"""


def look_prompt(script):
    return f"""These are the pictures of a post, in order, left to right and top to bottom. It goes public by itself and nobody else will look.
What each one should show:
{chr(10).join(f"{i}. {s['show']}" for i, s in enumerate(script['scenes'], 1))}

Refuse if a picture clearly shows something else, has deformed bodies or faces, garbled writing, a known character, brand or real person, or anything violent or sexual, or if the same character changes a lot between pictures. Ignore small differences.
Reply with OK alone, or FIX followed by the problems, in at most 5 lines."""


def verdict(text):
    """'' when approved, else the problems. Anything that is not a clear OK counts as refused."""
    text = text.strip().strip("*`\"").strip()
    if re.match(r"OK\b[\s.!*]*\Z", text):
        return ""
    return re.sub(r"\AFIX\W*", "", text)[:2000] or "The check did not approve it."


def captions(text, seconds, size=34):
    """Split a narration into short subtitles: [(start, end, text)], each with time in proportion to its length."""
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > size:
            lines.append(line)
            line = ""
        line = f"{line} {word}".strip()
    lines.append(line)
    total, at, out = sum(map(len, lines)) or 1, 0.0, []
    for x in lines:
        end = at + seconds * len(x) / total
        out.append((round(at, 2), round(end, 2), x))
        at = end
    return out
