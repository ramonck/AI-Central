"""Public port for the files being published: Instagram downloads them. Each has a secret name that works only during the post."""
import re
import secrets
from http.server import BaseHTTPRequestHandler

offered = {}  # name: file, or the bytes that prove the address works


def offer(path):
    """Returns (name, proof). path None: only a proof."""
    name, proof = secrets.token_urlsafe(32) + (path.suffix if path else ""), secrets.token_bytes(32)
    offered[name] = path or proof
    return name, proof


def withdraw(name):
    offered.pop(name, None)


def span(header, size):
    """(first, last) of a Range header, or None to send everything. Phones ask for videos in parts."""
    m = re.fullmatch(r"bytes=(\d{0,12})-(\d{0,12})", header or "")
    if not m or not (m[1] or m[2]):
        return None
    first, last = (int(m[1]), min(int(m[2] or size), size - 1)) if m[1] else (max(0, size - int(m[2])), size - 1)
    return (first, last) if first <= last else None


def send_file(handler, path, kind, extra=()):
    size = path.stat().st_size
    part = span(handler.headers.get("Range"), size)
    first, last = part or (0, size - 1)
    handler.send_response(206 if part else 200)
    for k, v in (("Content-Type", kind), ("Content-Length", str(last - first + 1)), ("Accept-Ranges", "bytes"), ("Cache-Control", "no-store"),
                 ("X-Content-Type-Options", "nosniff"), *extra):
        handler.send_header(k, v)
    if part:
        handler.send_header("Content-Range", f"bytes {first}-{last}/{size}")
    handler.end_headers()
    if handler.command == "HEAD":
        return
    with open(path, "rb") as f:
        f.seek(first)
        left = last - first + 1
        while left > 0 and (chunk := f.read(min(65536, left))):
            handler.wfile.write(chunk)
            left -= len(chunk)


class MediaHandler(BaseHTTPRequestHandler):
    server_version = "skynet"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 30

    def log_message(self, *args):
        pass

    def do_GET(self):
        item = offered.get(self.path[1:])
        if item is None:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if isinstance(item, bytes):
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(item)))
            self.end_headers()
            return self.wfile.write(item) if self.command == "GET" else None
        send_file(self, item, "image/jpeg" if item.suffix == ".jpg" else "video/mp4")

    do_HEAD = do_GET
