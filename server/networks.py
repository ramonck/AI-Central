"""Accounts on YouTube, Instagram and TikTok: connect once, keep the access alive, publish."""
import base64
import hashlib
import json
import re
import secrets
import time
from urllib.parse import parse_qs, urlencode, urlsplit

import media
from core import Refused, insert, one, person, setting, sql
from fetch import Uncertain, fetch, fetch_json
from providers import ApiError

NETWORKS = ("youtube", "instagram", "tiktok")
FORMATS = {"youtube": ("video",), "instagram": ("video", "drawing"), "tiktok": ("video",)}
BACK = "http://localhost:8791/"  # nothing listens there: the owner copies the address the browser stops at
GOOGLE, TIKTOK, INSTAGRAM = "https://oauth2.googleapis.com/token", "https://open.tiktokapis.com/v2", "https://graph.instagram.com"
YT = "https://www.googleapis.com"
UPLOADS = ("www.googleapis.com", "youtube.googleapis.com")  # where files may go
WAITS = (5, 10, 15, 30, 60, 60, 60, 60)  # seconds between questions while Instagram processes a file
pending = {}  # sign-ins in progress, by state


class NotSent(Exception):
    """Surely nothing was published, so trying again later is safe."""


def start(network, client, secret):
    """First half of the sign-in. Returns the address where the owner allows access."""
    if network not in ("youtube", "tiktok") or not all(isinstance(x, str) and re.fullmatch(r"[\w.~-]{5,300}", x.strip()) for x in (client, secret)):
        raise Refused("bad_client", "Paste the client ID and the client secret of your app.")
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    for k in [k for k, v in pending.items() if v["at"] < time.time() - 3600]:
        del pending[k]
    pending[state] = {"person": person(), "network": network, "client": client.strip(), "secret": secret.strip(), "verifier": verifier, "at": time.time()}
    common = {"redirect_uri": BACK, "response_type": "code", "state": state, "code_challenge_method": "S256"}
    hashed = hashlib.sha256(verifier.encode())
    if network == "youtube":
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
            **common, "client_id": client.strip(), "access_type": "offline", "prompt": "consent",
            "code_challenge": base64.urlsafe_b64encode(hashed.digest()).rstrip(b"=").decode(),
            "scope": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"})
    return "https://www.tiktok.com/v2/auth/authorize/?" + urlencode({  # TikTok wants the challenge in hexadecimal
        **common, "client_key": client.strip(), "scope": "user.info.basic,video.upload", "code_challenge": hashed.hexdigest()})


def post_form(url, fields):
    return fetch_json(url, {"Content-Type": "application/x-www-form-urlencoded"}, urlencode(fields).encode(), timeout=60)


def finish(address):
    """Second half: the owner pastes the address where the browser stopped."""
    back = parse_qs(urlsplit(address.strip()).query) if isinstance(address, str) else {}
    state, code = back.get("state", [""])[0], back.get("code", [""])[0]
    p = pending.pop(state) if pending.get(state, {}).get("person") == person() else None  # only who began can finish
    if not p or not code or p["at"] < time.time() - 3600:
        raise Refused("bad_return", "That address is not valid or has expired. Start again.")
    try:
        if p["network"] == "youtube":
            d = post_form(GOOGLE, {"client_id": p["client"], "client_secret": p["secret"], "code": code, "code_verifier": p["verifier"],
                                   "grant_type": "authorization_code", "redirect_uri": BACK})
            mine = fetch_json(YT + "/youtube/v3/channels?part=snippet&mine=true", bearer(d["access_token"]))
            if not mine.get("items"):
                raise Refused("no_channel", "This Google account has no YouTube channel yet. Create it and connect again.")
            who, name = mine["items"][0]["id"], mine["items"][0]["snippet"]["title"]
        else:
            d = post_form(TIKTOK + "/oauth/token/", {"client_key": p["client"], "client_secret": p["secret"], "code": code, "code_verifier": p["verifier"],
                                                     "grant_type": "authorization_code", "redirect_uri": BACK})
            user = fetch_json(TIKTOK + "/user/info/?fields=open_id,display_name", bearer(d["access_token"]))["data"]["user"]
            who, name = user["open_id"], user["display_name"]
        keys = {"client": p["client"], "secret": p["secret"], "refresh": d["refresh_token"]}
    except ApiError as e:
        raise Refused("network_refused", f"The network refused the connection: {e}.")
    except (LookupError, TypeError):
        raise Refused("network_refused", "The network did not give all the permissions. Start again and accept them all.")
    return save_account(p["network"], who, name, keys)


def connect_instagram(token):
    if not isinstance(token, str) or not re.fullmatch(r"[\w.-]{20,1000}", token.strip()):
        raise Refused("bad_client", "Paste the access token generated for your account.")
    if not setting("media_url"):
        raise Refused("no_media_url", "First give the public address of the files, because Instagram downloads the video from it.")
    try:
        me = fetch_json(f"{INSTAGRAM}/me?" + urlencode({"fields": "user_id,username", "access_token": token.strip()}))
        return save_account("instagram", str(me["user_id"]), str(me["username"]), {"token": token.strip(), "since": time.time()})
    except ApiError as e:
        raise Refused("network_refused", f"The network refused the connection: {e}.")
    except LookupError:
        raise Refused("network_refused", "The network did not answer properly.")


def save_account(network, who, name, keys):
    name = str(name)[:100]
    old = one("SELECT id FROM accounts WHERE network=? AND who=?", network, who)
    if old:
        sql("UPDATE accounts SET name=?, keys=?, problem=NULL WHERE id=?", name, json.dumps(keys), old["id"])
        return old["id"]
    return insert("INSERT INTO accounts(network,who,name,keys) VALUES(?,?,?,?)", network, who, name, json.dumps(keys))


def remove_account(account_id):
    for c in sql("SELECT accounts FROM channels"):
        if account_id in json.loads(c["accounts"]):
            raise Refused("account_used", "A channel uses this account. Remove it from the channel first.")
    sql("DELETE FROM accounts WHERE id=?", account_id)


def list_accounts():
    return [dict(a) for a in sql("SELECT id, network, name, problem FROM accounts ORDER BY network, name")]  # never the keys


def set_media_url(address):
    """Prove that the public address really reaches this server before Instagram depends on it."""
    address = address.strip().rstrip("/") if isinstance(address, str) else ""
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(:\d{1,5})?", address):
        raise Refused("bad_media_url", "Use the https address shown by tailscale funnel, with nothing after it.")
    name, proof = media.offer(None)
    try:
        good = fetch(f"{address}/{name}", timeout=30)[1] == proof
    except ApiError:
        good = False
    finally:
        media.withdraw(name)
    if not good:
        raise Refused("bad_media_url", "That address does not reach the files of this server.")
    sql("INSERT OR REPLACE INTO settings VALUES('media_url',?)", address)


def bearer(token):
    return {"Authorization": "Bearer " + token}


def access(a, keys):
    """A fresh access token. A refusal here means the owner must connect again."""
    try:
        if a["network"] == "instagram":
            if time.time() - keys["since"] > 5 * 86400:  # it lasts 60 days and each renewal restarts the count
                d = fetch_json(f"{INSTAGRAM}/refresh_access_token?" + urlencode({"grant_type": "ig_refresh_token", "access_token": keys["token"]}))
                keys.update(token=d["access_token"], since=time.time())
                sql("UPDATE accounts SET keys=? WHERE id=?", json.dumps(keys), a["id"])
            return keys["token"]
        fields = {"client_secret": keys["secret"], "grant_type": "refresh_token", "refresh_token": keys["refresh"]}
        if a["network"] == "youtube":
            return post_form(GOOGLE, {"client_id": keys["client"], **fields})["access_token"]
        d = post_form(TIKTOK + "/oauth/token/", {"client_key": keys["client"], **fields})
        keys["refresh"] = d["refresh_token"]  # each renewal cancels the previous one
        sql("UPDATE accounts SET keys=? WHERE id=?", json.dumps(keys), a["id"])
        return d["access_token"]
    except ApiError as e:
        if e.status in (400, 401, 403):
            sql("UPDATE accounts SET problem='reconnect' WHERE id=?", a["id"])
        raise NotSent(f"access was not renewed: {e}") from None
    except LookupError:
        sql("UPDATE accounts SET problem='reconnect' WHERE id=?", a["id"])
        raise NotSent("access was refused; connect the account again") from None


def keep_alive():
    """Channels may pause for weeks: renew the accesses that would expire meanwhile."""
    for a in sql("SELECT * FROM accounts WHERE network!='youtube' AND problem IS NULL"):
        try:
            access(a, json.loads(a["keys"]))
        except NotSent:
            pass


def publish(account_id, script, path, kids):
    """Returns {'link', 'state'}. Raises NotSent when trying again is safe, Uncertain when it may already be public."""
    a = one("SELECT * FROM accounts WHERE id=?", account_id)
    if not a:
        raise NotSent("the account was removed")
    token = access(a, json.loads(a["keys"]))
    tags = " ".join("#" + t for t in script["hashtags"])
    return {"youtube": youtube, "instagram": instagram, "tiktok": tiktok}[a["network"]](a, token, script, f"{script['caption']}\n\n{tags}".strip(), path, kids)


def trusted(address):
    """The upload address comes in an answer, so check that the file goes to the network itself."""
    host = urlsplit(address).hostname or ""
    return host in UPLOADS or host.endswith(".tiktokapis.com")


def before(call, *args, **options):
    """A step that publishes nothing: whatever goes wrong, it can be repeated."""
    try:
        return call(*args, **options)
    except ApiError as e:
        raise NotSent(str(e)) from None


def youtube(a, token, script, text, path, kids):
    size = str(path.stat().st_size)
    # containsSyntheticMedia shows the label for content made with AI
    video = {"snippet": {"title": script["title"], "description": text, "tags": script["hashtags"]},
             "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": kids, "containsSyntheticMedia": True}}
    headers, _ = before(fetch, YT + "/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                        {**bearer(token), "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": size}, video)
    target = headers.get("Location") or ""
    if not trusted(target):
        raise NotSent("YouTube did not accept the upload")
    with path.open("rb") as body:  # sent in pieces, never whole in memory
        d = sent(fetch_json, target, {**bearer(token), "Content-Type": "video/mp4", "Content-Length": size}, body, "PUT", timeout=600)
    if not re.fullmatch(r"[\w-]{5,20}", str(d.get("id"))):
        raise Uncertain("YouTube did not confirm the video")
    public = (d.get("status") or {}).get("privacyStatus") == "public"
    return {"link": "https://youtube.com/shorts/" + d["id"], "state": "public" if public else "private"}


def sent(call, *args, **options):
    """The step that publishes: a clear refusal is safe to repeat, silence is not."""
    try:
        return call(*args, **options)
    except ApiError as e:
        if 400 <= e.status < 500:
            raise NotSent(str(e)) from None
        raise Uncertain(str(e)) from None


def instagram(a, token, script, text, path, kids):
    base = setting("media_url")
    if not base:
        raise NotSent("the public address of the files is missing")
    name, _ = media.offer(path)
    try:
        link = f"{base}/{name}"
        kind = {"image_url": link} if path.suffix == ".jpg" else {"media_type": "REELS", "video_url": link}
        box = before(fetch_json, f"{INSTAGRAM}/{a['who']}/media", bearer(token), {**kind, "caption": text[:2200], "is_ai_generated": True}).get("id")
        for wait in WAITS:
            time.sleep(wait)
            state = before(fetch_json, f"{INSTAGRAM}/{box}?fields=status_code", bearer(token)).get("status_code")
            if state in ("FINISHED", "ERROR", "EXPIRED"):
                break
        if state != "FINISHED":
            raise NotSent(f"Instagram did not process the file ({state})")
        post = sent(fetch_json, f"{INSTAGRAM}/{a['who']}/media_publish", bearer(token), {"creation_id": box}).get("id")
    finally:
        media.withdraw(name)
    try:
        link = fetch_json(f"{INSTAGRAM}/{post}?fields=permalink", bearer(token)).get("permalink")
    except ApiError:
        link = None  # it is published; only the address is missing
    return {"link": link if str(link).startswith("https://www.instagram.com/") else f"https://www.instagram.com/{a['name']}/", "state": "public"}


def tiktok(a, token, script, text, path, kids):
    """TikTok only opens automatic public posts to audited apps and refuses private tools, so the video waits in the owner's inbox."""
    size = path.stat().st_size
    d = before(fetch_json, TIKTOK + "/post/publish/inbox/video/init/", bearer(token),
               {"source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}})
    target = str((d.get("data") or {}).get("upload_url"))
    if not trusted(target):
        raise NotSent("TikTok did not accept the upload")
    with path.open("rb") as body:
        sent(fetch, target, {"Content-Type": "video/mp4", "Content-Length": str(size), "Content-Range": f"bytes 0-{size - 1}/{size}"}, body, "PUT", timeout=600)
    return {"link": "https://www.tiktok.com/", "state": "inbox"}
