"""Measures how ready a repository is for generative AI: context file, index, file sizes and complexity. No AI, no tokens."""
import re

from project import CODE, SYMBOL, list_files

SOURCE = CODE | {".vue", ".svelte", ".c", ".h", ".cc", ".cpp", ".hpp", ".scala", ".dart", ".ex", ".lua", ".sh", ".css", ".scss", ".html"}
GUIDES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", ".github/copilot-instructions.md")  # what AIs read by themselves, best first
TEST = re.compile(r"(^|/)(tests?|specs?|__tests__|e2e)/|(^|/)(test_|conftest)[^/]*$|[._-](test|spec)s?\.[^/]+$", re.I)
SMALL = 12_000  # characters of code: reading all of it is cheaper than organizing it
LONG_GUIDE = 10_000  # it goes with every task, so it must stay short
BIG = 24_000  # about 6,000 tokens each time an AI opens the file
BRANCHES = 20  # decisions in one function; above this it is hard to change safely
FUNCTION = re.compile(r"^[ \t]*(?:(?:export|default|public|private|protected|internal|static|final|override|async|pub(?:\([^)]*\))?)[ \t]+)*"
                      r"(?:(?:[\w.]+[ \t]*=[ \t]*(?:async[ \t]+)?)?(?:def|function|func|fn|fun)\b[ \t*]*(?:\([^)\n]*\)[ \t]*)?(\w+)|(?:const|let|var)[ \t]+(\w+)[ \t]*=[^\n]*=>[ \t]*\{|"
                      r"(?!(?:if|for|while|switch|catch|return|else|do|with|match)\b)(?:[\w<>\[\],.?]+[ \t]+)*(\w+)[ \t]*\([^;\n]*\)[^;=\n]*\{[ \t]*$)", re.M)
DECISION = re.compile(r"\b(?:if|elif|for|while|case|when|catch|except|and|or)\b|&&|\|\||\?\?")
NOISE = re.compile(r"\"\"\".*?\"\"\"|'''.*?'''|/\*.*?\*/|//[^\n]*|^[ \t]*#[^\n]*|[ \t]#[ \t][^\n]*|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'", re.S | re.M)


def tokens(characters):
    """A usual estimate: about 4 characters per token."""
    return round(characters / 4)


def share(part, whole):
    return round(100 * part / whole) if whole else 0


def functions(text):
    """(name, characters, decisions) of each function, by plain rules that work for most languages. A function ends where the
    indentation goes back; one inside another counts only as part of it."""
    clean, done = NOISE.sub(" ", text), 0
    for m in FUNCTION.finditer(clean):
        if m.start() < done:
            continue
        indent, done = len(re.match(r"[ \t]*", m[0])[0]), len(clean)
        for line in re.finditer(r"\n([ \t]*)(?!\w+:[ \t]*\n)[^\s)}\]]", clean[m.end():]):
            if len(line[1]) <= indent:
                done = m.end() + line.start()
                break
        yield m[1] or m[2] or m[3], done - m.start(), len(DECISION.findall(clean, m.start(), done))


def names(text):
    return set(SYMBOL.findall(text))


def indexed(name, guide):
    """Does the context file say what this file, or its folder, is for?"""
    folder, _, base = name.rpartition("/")
    return bool(re.search(rf"(?<![\w.-]){re.escape(base)}(?![\w-])", guide) or (folder and re.search(rf"(?<![\w-]){re.escape(folder)}/", guide)))


def read(folder):
    """(path, text) of every file an AI could open."""
    for n in list_files(folder):
        path = folder / n
        try:
            if not path.is_symlink() and path.stat().st_size <= 2_000_000 and (n in GUIDES or path.suffix.lower() in SOURCE):
                yield n, path.read_text("utf-8")
        except (OSError, UnicodeDecodeError):
            pass


def measure(files):
    """`files` gives (path, text). The result has only names and numbers, never content."""
    sizes, guides, hard, inside = {}, {}, [], 0
    for name, text in files:  # one file in memory at a time
        if name in GUIDES:
            guides[name] = text
        elif name[name.rfind("."):].lower() in SOURCE:
            sizes[name] = len(text)
            for function, size, decisions in () if TEST.search(name) else functions(text):
                if decisions > BRANCHES:
                    hard.append((name, function, decisions))
                    inside += size
    total, own = sum(sizes.values()), {n: size for n, size in sizes.items() if not TEST.search(n)}
    guide = next((g for g in GUIDES if len(guides.get(g, "").strip()) >= 200), None)
    covers = share(sum(indexed(n, guides[guide]) for n in own), len(own)) if guide else 0
    big = sorted(((n, tokens(size)) for n, size in own.items() if size > BIG), key=lambda x: -x[1])
    code, small, problems = sum(own.values()), total <= SMALL, []
    if not small:
        big_share, hard_share = share(sum(size for size in own.values() if size > BIG), code), share(inside, code)
        problems = [p for p, wrong in (("guide", not guide), ("index", guide and covers < 80), ("guide_long", guide and len(guides[guide]) > LONG_GUIDE),
                                       ("big", big_share > 15), ("complex", hard_share > 20)) if wrong]
    return {"ready": not problems, "small": small, "problems": problems, "files": len(sizes), "tokens": tokens(total),
            "guide": guide, "guide_tokens": tokens(len(guides[guide])) if guide else 0, "covers": covers,
            "big": big[:8], "big_count": len(big), "complex": sorted(hard, key=lambda x: -x[2])[:8], "complex_count": len(hard),
            # opening the file where a piece of code lives: large files hold more code, so they are opened more often
            "typical": tokens(sum(size ** 2 for size in own.values()) / code) if code else 0}
