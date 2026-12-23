"""Applies the edits written by AIs that cannot open files. The path and content rules here are this computer's protection."""
import re

from project import SENSITIVE, SKIP, list_files, redact

BLOCK = re.compile(r"^<<<<<<<[ \t]*(\S[^\n]*?)[ \t]*\n(.*?)^=======[ \t]*\n(.*?)^>>>>>>>[^\n]*(?:\n|\Z)", re.M | re.S)
MARK = "[redacted]"
MAX_RESULT = 200_000
FORMAT = """ You cannot open or test files. Change them only with blocks in this exact format, one per change, and explain in at most 5 lines:
<<<<<<< path/of/file
whole lines copied exactly from the excerpt, enough to be unique in the file (empty to create a file)
=======
the new lines
>>>>>>>
"""


class Rejected(Exception):
    """An edit that must not be applied."""


def target(folder, name):
    name = name.strip("`\"'")
    parts = name.split("/")
    if any(p.startswith(".") or not p or p != p.strip() for p in parts) or re.search(r'[\\:*?"<>|\0]', name) \
            or SENSITIVE.search(name) or SKIP & set(parts):
        raise Rejected(f"not allowed: {name[:100]}")
    path, root = folder / name, folder.resolve()
    if path.is_symlink() or root not in path.resolve().parents:
        raise Rejected(f"outside the project: {name[:100]}")
    return name, path


def replace_lines(name, lines, old, new):
    """The AI saw the file with secrets removed, so compare with that view and keep the real lines."""
    seen = [redact(line) for line in lines]
    places = [i for i in range(len(lines) - len(old) + 1)
              if all(o in (lines[i + k], seen[i + k]) for k, o in enumerate(old))]
    if len(places) != 1:
        raise Rejected(f"the text to change was {'not found' if not places else 'found more than once'} in {name}")
    at = places[0]
    real = {seen[i]: lines[i] for i in range(at, at + len(old)) if MARK in seen[i]}
    new = [real.get(line, line) for line in new]
    if any(MARK in line for line in new):
        raise Rejected(f"it would overwrite a hidden secret in {name}")
    return lines[:at] + new + lines[at + len(old):]


def read_edits(folder, text):
    """Check every block against the files. Returns the AI's explanation, {path: new content} and {path: old bytes}. Writes nothing."""
    known, files, before = set(list_files(folder)), {}, {}
    text = text.replace("\r\n", "\n")
    blocks = BLOCK.findall(text)
    rest = BLOCK.sub("", text)
    if not blocks or re.search(r"^(<<<<<<<|=======|>>>>>>>)", rest, re.M):
        raise Rejected("the edits came in a wrong format")
    for name, old, new in blocks:
        name, path = target(folder, name)
        if re.search(r"^(<<<<<<<|=======)", new, re.M):
            raise Rejected("the edits came in a wrong format")
        if path not in files:
            if path.exists():
                if name not in known or not path.is_file():
                    raise Rejected(f"not allowed: {name}")
                before[path] = path.read_bytes()
                try:
                    files[path] = before[path].decode("utf-8")
                except UnicodeDecodeError:
                    raise Rejected(f"{name} is not a text file")
            elif old.strip():
                raise Rejected(f"{name} does not exist")
        if not old.strip():
            if path in files:
                raise Rejected(f"{name} already exists")
            if MARK in new:
                raise Rejected(f"it would write a hidden secret in {name}")
            files[path] = new
            continue
        crlf = "\r\n" in files[path]
        lines = replace_lines(name, files[path].replace("\r\n", "\n").split("\n"), old.split("\n")[:-1], new.split("\n")[:-1])
        files[path] = ("\r\n" if crlf else "\n").join(lines)
    return re.sub(r"^```\w*\n\s*```\n?", "", rest, flags=re.M).strip(), files, before


def apply_edits(folder, text):
    """Apply every block or none. Returns the AI's explanation and the changed files."""
    rest, files, before = read_edits(folder, text)
    try:
        for path, content in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode("utf-8"))
    except OSError:
        for path in files:  # put everything back
            path.write_bytes(before[path]) if path in before else path.unlink(missing_ok=True)
        raise Rejected("the files could not be written")
    return (rest + "\n\n" if rest else "") + "Files changed: " + ", ".join(p.relative_to(folder).as_posix() for p in files)


def save_edits(folder, text):
    """The outcome of a step that answers with edits: status, text, tokens, when the quota resets."""
    try:
        return "done", redact(apply_edits(folder, text))[:MAX_RESULT], 0, None
    except Rejected as e:
        return "rejected", f"No file was changed: {e}.", 0, None
