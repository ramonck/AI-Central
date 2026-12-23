"""Pages made by the AIs: taking them out of an answer, and running them with their tests in a sandboxed browser."""
import json
import re

# Nothing from outside loads and nothing gets out, so a page can neither spy nor break when a site is down.
POLICY = ("default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' blob:; style-src 'unsafe-inline'; img-src data: blob:; "
          "media-src data: blob:; font-src data:; worker-src blob:")
SANDBOX = f"sandbox allow-scripts allow-pointer-lock; frame-ancestors 'self'; {POLICY}"

WATCH = """(() => {
  const r = { passed: [], failed: [], errors: [], findings: [] }, list = [];
  const note = (e) => { if (r.errors.length < 10) r.errors.push(String((e && e.message) || e).slice(0, 300)); };
  addEventListener('error', (e) => note(e.message ? e.message + ' (line ' + e.lineno + ')' : 'a file did not load'), true);
  addEventListener('unhandledrejection', (e) => note(e.reason));
  document.addEventListener('securitypolicyviolation', (e) => note('blocked from outside: ' + e.blockedURI));
  const check = (name, fn) => list.push([String(name), fn]), wait = (ms) => new Promise((ok) => setTimeout(ok, ms));
  // the tests get their tools as arguments, because a page may well have its own `check` or `wait`
  Object.defineProperty(window, 'skynetTests', { value: (tests) => tests(check, wait).catch((e) => note('tests: ' + ((e && e.message) || e))) });
  const limit = (p, ms) => Promise.race([p, wait(ms).then(() => { throw new Error('took too long'); })]);
  const send = () => parent.postMessage({ skynet: TOKEN, report: r }, '*');
  addEventListener('load', async () => {
    // a page that is not visible does not draw, and its animations would look broken
    r.stalled = !(await Promise.race([new Promise((ok) => requestAnimationFrame(() => ok(true))), wait(4000)]));
    if (r.stalled) return send();
    await wait(500);
    for (const [name, fn] of list) {
      try {
        if ((await limit(Promise.resolve().then(fn), 5000)) === false) throw new Error('returned false');
        r.passed.push(name.slice(0, 300));
      } catch (e) {
        r.failed.push((name + ': ' + ((e && e.message) || e)).slice(0, 400));
      }
    }
    if (!list.length) await wait(2500);
    r.findings = [].concat(window.FINDINGS || []).slice(0, 40).map((x) => (typeof x === 'string' ? x : JSON.stringify(x)).slice(0, 300));
    send();
  });
})();"""


def fenced(text, *names):
    """The content of the longest code block, or None."""
    blocks = re.findall(r"^```(?:%s)?[ \t]*\n(.*?)^```" % "|".join(names), text, re.M | re.S | re.I)
    return max(blocks, key=len).strip() if blocks else None


def page_in(text):
    """The complete HTML page of an answer, or None when there is none or it was cut."""
    low = text.lower()
    start = min((i for i in (low.find("<!doctype html"), low.find("<html")) if i >= 0), default=-1)
    end = low.rfind("</html>")
    return text[start:end + 7] if 0 <= start < end else None


def tests_in(text):
    code = fenced(text, "js", "javascript") or text.strip()
    return code if re.search(r"\bcheck\s*\(", code) else None


def script(code):
    return "<script>" + re.sub(r"<(?=/script|!--)", r"\\x3C", code, flags=re.I) + "</script>"


def runnable(page, tests, token):
    """The page with the watcher before everything else and the tests at the end."""
    head = f'<meta http-equiv="Content-Security-Policy" content="{POLICY}">' + script(WATCH.replace("TOKEN", json.dumps(token)))
    at = re.search(r"<head[^>]*>", page, re.I) or re.search(r"<html[^>]*>", page, re.I) or re.search(r"<!doctype[^>]*>", page, re.I)
    page = page[:at.end()] + head + page[at.end():] if at else head + page
    end = page.lower().rfind("</body>")
    end = end if end >= 0 else page.lower().rfind("</html>")
    return page[:end] + (script("skynetTests(async (check, wait) => {\n" + tests + "\n});") if tests else "") + page[end:]


def clean_report(report):
    """What a browser sent, reduced to what the rest of the code expects."""
    if not isinstance(report, dict) or report.get("stalled"):
        return None
    texts = lambda key, n: [str(x)[:400] for x in (report.get(key) if isinstance(report.get(key), list) else [])[:n]]
    return {"passed": texts("passed", 80), "failed": texts("failed", 80), "errors": texts("errors", 10), "findings": texts("findings", 40)}
