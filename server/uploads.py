"""HTTP of the attached files: the upload and the download, both in pieces."""
import shutil
from types import SimpleNamespace
from urllib.parse import quote

import attachments
from core import Refused


class Uploads:
    """Part of routes.WebHandler."""

    def receive(self):
        return attachments.receive(SimpleNamespace(read=self.pull), self.unread, self.headers.get("X-Name"))

    def send_attached(self, file_id):
        try:
            f, file, kind = attachments.original(file_id)
        except (Refused, OSError):
            return self.fail(404, "not_found", "not found")
        with file:
            self.send_response(200)
            for k, v in (("Content-Type", kind), ("Content-Length", str(f["size"])), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                         ("Content-Security-Policy", "default-src 'none'; sandbox"),  # it came from outside: it never opens as a page of Skynet
                         ("Content-Disposition", ("inline" if f["kind"] == "image" else "attachment") + "; filename*=UTF-8''" + quote(f["name"], safe=""))):
                self.send_header(k, v)
            self.end_headers()
            shutil.copyfileobj(file, self.wfile, 65536)
