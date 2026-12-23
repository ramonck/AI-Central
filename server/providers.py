"""API providers: addresses, key checks and the HTTP call. Any service in the OpenAI chat completions format works."""
import ipaddress
import json
import re
import socket
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

# name: (label, base address, page where the key is created, example model)
PRESETS = {
    "deepseek": ("DeepSeek", "https://api.deepseek.com", "https://platform.deepseek.com/api_keys", "deepseek-flash"),
    "qwen": ("Qwen", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "https://www.alibabacloud.com/help/en/model-studio/get-api-key", "qwen-plus"),
    "qwen-china": ("Qwen (China)", "https://dashscope.aliyuncs.com/compatible-mode/v1", "https://help.aliyun.com/zh/model-studio/get-api-key", "qwen-plus"),
    "kimi": ("Kimi", "https://api.moonshot.ai/v1", "https://platform.kimi.ai", "kimi-k3"),
    "kimi-china": ("Kimi (China)", "https://api.moonshot.cn/v1", "https://platform.kimi.com", "kimi-k3"),
    "glm": ("GLM (Z.ai)", "https://api.z.ai/api/paas/v4", "https://z.ai/manage-apikey/apikey-list", "glm-5.4"),
    "glm-china": ("GLM (China)", "https://open.bigmodel.cn/api/paas/v4", "https://open.bigmodel.cn", "glm-5.4"),
    "minimax": ("MiniMax", "https://api.minimax.io/v1", "https://platform.minimax.io", "MiniMax-M4"),
    "minimax-china": ("MiniMax (China)", "https://api.minimax.cn/v1", "https://platform.minimax.cn", "MiniMax-M4"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1", "https://openrouter.ai/keys", ""),
    "muse": ("Muse (Meta)", "https://api.meta.ai/v1", "https://dev.meta.ai/", "muse-spark-1.3"),
    "openai": ("OpenAI", "https://api.openai.com/v1", "https://platform.openai.com/api-keys", ""),
    "gemini": ("Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "https://aistudio.google.com/apikey", ""),
    "grok": ("Grok", "https://api.x.ai/v1", "https://console.x.ai", ""),
    "ollama": ("Ollama", "http://127.0.0.1:11434/v1", "https://ollama.com/download", ""),
}
CHAT = "/chat/completions"
# Many current models think before answering and the thinking counts here, so a small limit returns an empty answer.
OUTPUT_TOKENS = {"simple": 8_000, "medium": 16_000, "hard": 32_000}
EFFORT = {"simple": "low", "medium": "medium", "hard": "high"}  # limits the thinking, which is paid as output
CUT = {"length", "max_tokens", "model_context_window_exceeded", "content_filter", "sensitive", "insufficient_system_resource",
       "aborted", "network_error"}
MAX_SECONDS = 600
# status: (code the page translates, message)
WHY = {400: ("api_model", "request refused; check the model name"), 401: ("api_key", "key rejected"), 403: ("api_key", "key without permission"),
       402: ("api_credit", "no credits or key limit reached"), 404: ("api_model", "model not found"),
       415: ("api_model", "request refused"), 422: ("api_model", "request refused; check the model name"),
       429: ("api_limit", "limit reached or too many requests")}


class ApiError(Exception):
    """Its text never contains the key or the provider's own message."""

    def __init__(self, message, status=0):
        super().__init__(message)
        self.status, self.code = status, WHY.get(status, ("api_silent",))[0]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):  # following one would hand the key to another address
        return None


def preset_url(name):
    return PRESETS[name][1] + CHAT if name in PRESETS else None


def chat_url(address):
    address = address.strip().rstrip("/")
    return address if address.endswith(CHAT) else address + CHAT


def public_url(address):
    """The chat address, or None unless it is https on the public internet: the page must not reach the server's own network."""
    try:
        url = urlsplit(address)
        if url.scheme != "https" or not url.hostname or "@" in url.netloc or url.query or url.fragment or re.search(r"[\s\\]", address):
            return None
        found = {x[4][0] for x in socket.getaddrinfo(url.hostname, url.port or 443, type=socket.SOCK_STREAM)}
        good = found and all(ipaddress.ip_address(ip.split("%")[0]).is_global for ip in found)
    except (OSError, ValueError):
        return None
    return chat_url(address) if good else None


def request(url, key, body=None):
    headers = {"Content-Type": "application/json", "User-Agent": "skynet/1.0", **({"Authorization": "Bearer " + key} if key else {})}
    deadline, parts, size = time.monotonic() + MAX_SECONDS, [], 0
    try:
        opener = urllib.request.build_opener(NoRedirect)
        with opener.open(urllib.request.Request(url, body and json.dumps(body).encode(), headers), timeout=240 if body else 20) as r:
            while chunk := r.read1(65536):  # slow answers arrive with blank lines that keep the connection open
                parts.append(chunk)
                size += len(chunk)
                if size > 20_000_000 or time.monotonic() > deadline:
                    raise ApiError("the answer took too long")
        return json.loads(b"".join(parts))
    except urllib.error.HTTPError as e:
        e.close()
        raise ApiError(WHY.get(e.code, ("", f"error {e.code}"))[1], e.code) from None
    except (OSError, ValueError, RecursionError):
        raise ApiError("did not answer properly") from None


def list_models(url, key):
    """Model names, or None when this service has no usable list. Raises ApiError when the key or the address is bad."""
    base = url[:-len(CHAT)]
    if base == PRESETS["openrouter"][1]:  # its list is public, so it proves nothing about the key
        request(base + "/key", key)
    try:
        rows = request(base + "/models", key)["data"]
        names = [str(m["id"])[7:] if str(m["id"]).startswith("models/") else str(m["id"]) for m in rows]
    except ApiError as e:
        if e.status in (0, 401, 402, 403):
            raise
        return None
    except (KeyError, TypeError):
        return None
    return sorted(set(names), key=str.lower)[:1000] or None


def chat(provider, url, key, model, system, prompt, level="medium", pictures=()):
    """Returns (text, cut, usage). cut: the provider stopped before the end. pictures: [(type, base64)]."""
    if pictures:
        prompt = [{"type": "image_url", "image_url": {"url": f"data:{kind};base64,{data}"}} for kind, data in pictures] + [{"type": "text", "text": prompt}]
    messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
    limit = "max_completion_tokens" if provider in ("openai", "kimi", "kimi-china") else "max_tokens"
    extra = {limit: OUTPUT_TOKENS[level]}
    effort = {}
    if provider == "deepseek":  # it thinks by default at high effort, and treats medium as high
        effort = {"thinking": {"type": "disabled"}} if level == "simple" else {"reasoning_effort": "low" if level == "medium" else "high"}
    elif provider in ("openai", "gemini"):
        effort = {"reasoning_effort": EFFORT[level]}
    elif provider == "openrouter":
        effort = {"reasoning": {"effort": EFFORT[level]}}
    body = {"model": model, "messages": messages}
    tries = [{**body, **extra, **effort}] + ([{**body, **extra}] if effort else []) + [body]
    for i, attempt in enumerate(tries):  # some models refuse the effort, or accept less output or other option names
        try:
            data = request(url, key, attempt)
            break
        except ApiError as e:
            if e.status != 400 or i == len(tries) - 1:
                raise
    try:
        choice = data["choices"][0]
        text, usage = choice["message"].get("content") or "", data.get("usage") or {}
        cut = str(choice.get("finish_reason") or "").lower() in CUT
        if not isinstance(text, str) or not isinstance(usage, dict):
            raise TypeError
    except (KeyError, IndexError, TypeError, AttributeError):
        raise ApiError("did not answer properly") from None
    text = re.sub(r"\A\s*<think>.*?(</think>\s*|\Z)", "", text, flags=re.S)  # open models may put their thinking in the answer
    return text, cut, usage
