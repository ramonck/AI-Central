"""Free checks of an optimization, before it reaches the files: it may not lose code, touch tests or leave the index incomplete."""
from readiness import LONG_GUIDE, TEST, indexed, names, read


def broken_rules(rules, changed, old, folder):
    """`rules` is {"index": file} or {"move": true}; `old` gives the earlier text of a file, or None. Returns what is wrong, or ""."""
    if rules.get("index"):
        return index_problems(rules["index"], changed, folder)
    tests = [n for n in changed if TEST.search(n)]
    if tests:
        return "Do not change tests: " + ", ".join(tests[:10])
    before, after = set(), set()
    for n in changed:
        before |= names(old(n) or "")
        path = folder / n
        after |= names(path.read_text("utf-8", "ignore")) if path.is_file() and not path.is_symlink() else set()
    lost = sorted(before - after)
    return "These names disappeared: " + ", ".join(lost[:20]) if lost else ""


def index_problems(guide, changed, folder):
    extra = [n for n in changed if n != guide]
    if extra:
        return f"Change only {guide}. You also changed: " + ", ".join(extra[:10])
    path = folder / guide
    text = path.read_text("utf-8", "ignore") if path.is_file() and not path.is_symlink() else ""
    if len(text.strip()) < 200:
        return f"{guide} is empty or almost empty."
    if len(text) > LONG_GUIDE:
        return f"{guide} goes with every task, so it must be shorter: it has {len(text)} characters and the limit is {LONG_GUIDE}."
    own = [n for n, _ in read(folder) if n != guide and not TEST.search(n) and not n.endswith(".md")]
    missing = [n for n in own if not indexed(n, text)]
    if len(missing) > len(own) * 0.1:
        return "The index does not mention these files, nor their folders (write a folder as its path and a final /): " + ", ".join(missing[:40])
    return ""
