"""Pictures and voices for the channels, from Gemini or any service in the OpenAI format."""
import base64
import io
import ipaddress
import json
import secrets
import socket
import struct
import wave
import zlib
from urllib.parse import urlsplit

from api import charge, check_cap
from core import VALID_MODEL, VALID_NAME, Refused, one, setting, sql
from costs import month, record_usage
from fetch import fetch, fetch_json
from providers import CHAT, ApiError
from script import verdict

GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/"
# What the page suggests for Gemini, US$ per picture and per spoken minute (list prices of December 2026, rounded up).
SUGGESTED = {"image_provider": "gemini", "image_model": "gemini-nano-banana-2.1", "image_price": 0.034,
             "voice_provider": "gemini", "voice_model": "gemini-3.8-flash-tts", "voice_price": 0.03, "voice": "Kore", "eye": ""}


def studio():
    return json.loads(setting("studio", "{}"))


def price_of(d, key):
    value = d.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100:
        raise Refused("bad_price", "Prices must be numbers in US$, from 0 to 100.")
    return value


def save_studio(d):
    new = {k: d.get(k) or "" for k in SUGGESTED if not k.endswith("_price")}
    for part in ("image", "voice"):
        provider, model = new[part + "_provider"], new[part + "_model"]
        if part == "voice" and not provider:  # drawings need no voice
            new.update(voice_model="", voice="", voice_price=0)
            continue
        if not one("SELECT 1 FROM providers WHERE name=?", str(provider)):
            raise Refused("studio_provider", "Connect the service of the pictures and voices first.")
        if not isinstance(model, str) or not VALID_MODEL.match(model):
            raise Refused("bad_model", "Invalid model name.")
        new[part + "_price"] = price_of(d, part + "_price")
    if new["voice_provider"] and (not isinstance(new["voice"], str) or not VALID_NAME.match(new["voice"])):
        raise Refused("studio_voice", "Give the name of a voice, such as Kore.")
    if new["eye"]:
        test_eye(new["eye"])
    sql("INSERT OR REPLACE INTO settings VALUES('studio',?)", json.dumps(new))


def service(name):
    row = one("SELECT * FROM providers WHERE name=?", name)
    if not row:
        raise Refused("studio_provider", f"{name} is not connected any more.")
    return row["url"][:-len(CHAT)] if row["url"].endswith(CHAT) else row["url"], row["key"]


def pay(name, dollars):
    sql("INSERT INTO spending VALUES(?,?) ON CONFLICT(month) DO UPDATE SET dollars=dollars+excluded.dollars", month(), dollars)
    record_usage(name, 0, dollars)
    return dollars


def gemini(model, key, parts, config):
    data = fetch_json(f"{GEMINI}{model}:generateContent", {"x-goog-api-key": key},
                      {"contents": [{"role": "user", "parts": parts}], "generationConfig": config}, timeout=300)
    try:
        for part in data["candidates"][0]["content"]["parts"]:
            blob = part.get("inlineData")
            if blob and not part.get("thought"):
                return blob.get("mimeType", ""), base64.b64decode(blob["data"])
    except (LookupError, TypeError, AttributeError, ValueError):
        pass
    raise ApiError("refused to make this one", 422)  # a safety filter answers without a picture


def make_image(prompt, references=(), aspect="9:16"):
    """Returns (picture bytes, cost). references: pictures of the characters, so they always look the same."""
    s = studio()
    if not s.get("image_model"):
        raise Refused("studio_missing", "Choose the service of the pictures in the studio.")
    check_cap(s["image_price"] > 0)
    base, key = service(s["image_provider"])
    if s["image_provider"] == "gemini":
        parts = [{"text": prompt}] + [{"inlineData": {"mimeType": kind_of(r), "data": base64.b64encode(r).decode()}} for r in references]
        picture = gemini(s["image_model"], key, parts, {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": aspect, "imageSize": "1K"}})[1]
    else:
        picture = open_image(base, key, s["image_model"], prompt, references)
    return picture, pay(s["image_model"], s["image_price"])


def kind_of(picture):
    return "image/png" if picture[:4] == b"\x89PNG" else "image/webp" if picture[8:12] == b"WEBP" else "image/jpeg"


def open_image(base, key, model, prompt, references):
    auth = {"Authorization": "Bearer " + key} if key else {}
    options = [{"size": "1024x1536"}, {}]  # some services use other sizes; the video is cropped anyway
    data = None
    if references:
        try:
            data = fetch_json(base + "/images/edits", *form(auth, {"model": model, "prompt": prompt, **options[0]}, references), timeout=300)
        except ApiError as e:
            if e.status not in (400, 404, 405, 415, 422):
                raise
    for extra in options if data is None else ():
        try:
            data = fetch_json(base + "/images/generations", auth, {"model": model, "prompt": prompt, **extra}, timeout=300)
            break
        except ApiError as e:
            if e.status != 400 or not extra:
                raise
    try:
        item = data["data"][0]
        return base64.b64decode(item["b64_json"]) if item.get("b64_json") else download(item["url"])
    except (LookupError, TypeError, AttributeError, ValueError):
        raise ApiError("did not answer properly") from None


def form(headers, fields, pictures):
    """A multipart body: returns (headers, bytes)."""
    mark, body = secrets.token_hex(16), io.BytesIO()
    for name, value in fields.items():
        body.write(f'--{mark}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    for i, p in enumerate(pictures):
        kind = kind_of(p)
        body.write(f'--{mark}\r\nContent-Disposition: form-data; name="image[]"; filename="{i}.{kind[6:]}"\r\nContent-Type: {kind}\r\n\r\n'.encode() + p + b"\r\n")
    body.write(f"--{mark}--\r\n".encode())
    return {**headers, "Content-Type": "multipart/form-data; boundary=" + mark}, body.getvalue()


def download(url):
    """A picture given as a link: only https on the public internet, never the server's own network."""
    try:
        parts = urlsplit(url)
        found = {x[4][0] for x in socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)}
        good = parts.scheme == "https" and found and all(ipaddress.ip_address(ip.split("%")[0]).is_global for ip in found)
    except (OSError, ValueError, TypeError):
        good = False
    if not good:
        raise ApiError("gave a picture address that is not public")
    return fetch(url)[1]


def make_voice(text, style=""):
    """Returns (WAV bytes, cost)."""
    s = studio()
    if not s.get("voice_model"):
        raise Refused("studio_missing", "Choose the service of the voice in the studio.")
    check_cap(s["voice_price"] > 0)
    base, key = service(s["voice_provider"])
    if s["voice_provider"] == "gemini":
        part = {"text": text, **({"speech_metadata": {"style": style}} if style else {})}
        kind, sound = gemini(s["voice_model"], key, [part], {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"voice": s["voice"]}}})
        if sound[:4] != b"RIFF":  # headerless samples: audio/L16;rate=24000
            rate = kind.partition("rate=")[2].split(";")[0]
            out = io.BytesIO()
            with wave.open(out, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(int(rate) if rate.isdigit() else 24000)
                w.writeframes(sound)
            sound = out.getvalue()
    else:
        sound = fetch(base + "/audio/speech", {"Authorization": "Bearer " + key} if key else {},
                      {"model": s["voice_model"], "input": text, "voice": s["voice"], "response_format": "wav"}, timeout=300)[1]
    minutes = max(1, len(text)) / 900  # about 15 characters per second
    return sound, pay(s["voice_model"], s["voice_price"] * minutes)


def ask_eye(name, prompt, picture):
    """Ask a connected AI that sees pictures. Returns (text, cost)."""
    ai = one("SELECT a.*, p.url, p.key FROM ais a JOIN providers p ON p.name=a.provider WHERE a.name=? AND a.enabled=1", name)
    if not ai:
        raise Refused("studio_eye", f"{name} cannot check the pictures: it is disabled or was removed.")
    check_cap(ai["paid"])
    link = f"data:{kind_of(picture)};base64,{base64.b64encode(picture).decode()}"
    data = fetch_json(ai["url"], {"Authorization": "Bearer " + ai["key"]} if ai["key"] else {}, {"model": ai["model"], "messages": [
        {"role": "user", "content": [{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": link}}]}]}, timeout=240)
    try:
        text, usage = data["choices"][0]["message"].get("content") or "", data.get("usage") or {}
    except (LookupError, TypeError, AttributeError):
        raise ApiError("did not answer properly") from None
    return str(text), charge(name, usage, ai["paid"], ai["price_in"], ai["price_out"])[0] or 0


def test_eye(name):
    """A red square proves that this AI really sees pictures."""
    raw = b"".join(b"\0" + b"\xff\0\0" * 64 for _ in range(64))
    chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    red = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 64, 64, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    try:
        text = ask_eye(name, "What color is this picture? Reply with one English word.", red)[0]
    except ApiError as e:
        raise Refused("studio_eye", f"{name} could not check a picture: {e}.")
    if "red" not in text.lower():
        raise Refused("studio_eye", f"{name} does not seem to see pictures. Choose another AI.")


def look(prompt, picture):
    """Returns (problems, cost). No problems means approved."""
    text, cost = ask_eye(studio()["eye"], prompt, picture)
    return verdict(text), cost
