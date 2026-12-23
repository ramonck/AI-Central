"""One HTTP call to another service: never follows redirects, never puts keys or the service's text in errors."""
import json
import time
import urllib.error
import urllib.request

from providers import WHY, ApiError, NoRedirect

MAX_BYTES = 60_000_000


class Uncertain(ApiError):
    """The service may or may not have done it, so the caller must not repeat what cannot be undone."""


def fetch(url, headers=None, body=None, method=None, timeout=120):
    """Returns (headers, bytes). body: dict (sent as JSON), bytes, an open file (give its Content-Length) or None. Raises ApiError; its status is 0 when there was no answer."""
    headers = {"User-Agent": "skynet/1.0", **(headers or {})}
    if isinstance(body, dict):
        headers["Content-Type"], body = "application/json; charset=UTF-8", json.dumps(body).encode()
    deadline, parts, size = time.monotonic() + max(timeout, 600), [], 0
    try:
        opener = urllib.request.build_opener(NoRedirect)
        with opener.open(urllib.request.Request(url, body, headers, method=method), timeout=timeout) as r:
            while chunk := r.read1(65536):
                parts.append(chunk)
                size += len(chunk)
                if size > MAX_BYTES or time.monotonic() > deadline:
                    raise ApiError("the answer took too long")
            return r.headers, b"".join(parts)
    except urllib.error.HTTPError as e:
        detail = reason(e)
        e.close()
        raise ApiError(WHY.get(e.code, ("", f"error {e.code}"))[1] + detail, e.code) from None
    except (OSError, ValueError):
        raise Uncertain("did not answer properly") from None


def reason(e):
    """Only the short machine code of the error, such as quotaExceeded: the free text could repeat private data."""
    try:
        error = json.loads(e.read(20_000)).get("error")
        code = error.get("code") if isinstance(error, dict) else error
        if isinstance(error, dict) and error.get("errors"):
            code = error["errors"][0].get("reason")
        code = str(code)
        return f" ({code})" if code.replace("_", "").replace(".", "").isalnum() and len(code) < 60 else ""
    except (OSError, ValueError, AttributeError, LookupError, TypeError):
        return ""


def fetch_json(*args, **options):
    try:
        data = json.loads(fetch(*args, **options)[1] or b"{}")
    except (ValueError, RecursionError):
        raise Uncertain("did not answer properly") from None
    if not isinstance(data, dict):
        raise Uncertain("did not answer properly")
    return data
