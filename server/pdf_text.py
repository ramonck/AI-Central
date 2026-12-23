"""Reads what is written inside a PDF: its values, and the drawing commands that carry the text of a page."""
import re

SPACE = rb"\0\t\n\f\r "
TOKEN = re.compile(rb"[" + SPACE + rb"]*(?:%[^\r\n]*[\r\n][" + SPACE + rb"]*)*(<<|>>|\[|\]|/[^" + SPACE + rb"()<>\[\]{}/%]*|\(|<[0-9A-Fa-f" + SPACE
                   + rb"]*>|[^" + SPACE + rb"()<>\[\]{}/%]+|[{})<>])")
ESCAPE = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}


class Name(str):
    pass


class Ref(int):
    pass


class Word(bytes):
    """An operator, such as Tj."""


class End(Exception):
    pass


def string(data, at):
    """A text between parentheses. Returns (bytes, where it ends)."""
    out, depth = [], 1
    for m in re.compile(rb"\\([nrtbf()\\]|[0-7]{1,3}|\r\n|.)|[()]|[^\\()]+", re.S).finditer(data, at):
        piece = m[0]
        if piece == b"(":
            depth += 1
        elif piece == b")":
            depth -= 1
            if not depth:
                return b"".join(out), m.end()
        elif m[1]:
            c = m[1]
            piece = ESCAPE.get(c) or (bytes([int(c, 8) & 255]) if c.isdigit() else b"" if c in (b"\r\n", b"\n", b"\r") else c)
        out.append(piece)
    raise End


def value(data, at, depth=0):
    """Reads one value. Returns (value, where it ends)."""
    m = TOKEN.match(data, at)
    if not m or depth > 40:
        raise End
    token, at = m[1], m.end()
    first = token[:1]
    if first == b"/":
        return Name(re.sub(rb"#([0-9A-Fa-f]{2})", lambda x: bytes([int(x[1], 16)]), token[1:]).decode("latin-1")), at
    if token == b"(":
        return string(data, at)
    if token == b"<<" or token == b"[":
        items = []
        while True:
            item, at = value(data, at, depth + 1)
            if type(item) is Word:
                if item == (b">>" if token == b"<<" else b"]"):
                    break
                if item == b"R" and len(items) > 1 and type(items[-2]) is int:
                    items[-2:] = [Ref(items[-2])]
                    continue
                item = {b"true": True, b"false": False}.get(item)
            items.append(item)
        return (items if token == b"[" else {k: v for k, v in zip(items[::2], items[1::2]) if type(k) is Name}), at
    if first == b"<" and token != b"<":
        digits = re.sub(rb"[^0-9A-Fa-f]", b"", token)
        return bytes.fromhex((digits + b"0" * (len(digits) % 2)).decode()), at
    if first in b"+-.0123456789":
        try:
            return (float(token) if b"." in token else int(token)) if len(token) < 30 else 0, at
        except ValueError:
            pass
    return Word(token), at


def number(x):
    return x if type(x) in (int, float) else 0


def times(a, b):
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


class Reader:
    """Runs the drawing commands of a page and keeps only the text, with spaces and lines guessed from the positions."""

    def __init__(self, pdf, pictures):
        self.pdf, self.pictures, self.parts, self.end = pdf, pictures, [], None
        self.length = 0

    def text(self):
        return "".join(self.parts)

    def run(self, data, resources, matrix=(1, 0, 0, 1, 0, 0), depth=0):
        pdf, stack, saved, at, steps = self.pdf, [], [], 0, 0
        now, line, font, size, lead, gap, wide, scale, rise = (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, 0), None, 1, 0, 0, 0, 1, 0

        def show(text):
            nonlocal now
            if not font or type(text) is not bytes:
                return
            double, codes, widths, default = font
            place = times(now, matrix)
            em = size * (abs(place[3]) + abs(place[1]) or 1) or 1
            points = [int.from_bytes(text[i:i + 2], "big") for i in range(0, len(text) - 1, 2)] if double else text
            letters_, moved = [], 0
            for c in points:
                got = codes.get(c)
                pdf.seen += 1
                pdf.odd += got is None
                letters_.append(got or "")
                moved += (widths.get(c, default) / 1000 * size + gap + (wide if c == 32 and not double else 0)) * scale
            said = "".join(letters_)
            if self.end and said:
                dx, dy = place[4] - self.end[0], place[5] - self.end[1]
                along, across = (dx, dy) if abs(place[0]) >= abs(place[1]) else (dy, dx)
                last = self.parts[-1][-1:] if self.parts else ""
                if abs(across) > 0.4 * abs(em):
                    self.parts.append("\n\n" if abs(across) > 2.2 * abs(em) else "\n")
                elif along < -abs(em) or along > 1.2 * abs(em):
                    self.parts.append("  ")
                elif along > 0.17 * abs(em) and last != " " and said[0] != " ":
                    self.parts.append(" ")
            if said:
                self.parts.append(said)
                self.length += len(said)
            now = times((1, 0, 0, 1, moved, 0), now)
            place = times(now, matrix)
            self.end = place[4], place[5]

        while self.length < 100_000:
            try:
                item, at = value(data, at)
            except (End, RecursionError):
                break
            if type(item) is not Word:
                stack.append(item)
                if len(stack) > 500:
                    del stack[:250]
                continue
            steps += 1
            if steps % 2000 == 0 and not pdf.out.spend(0):
                break
            n = [number(x) for x in stack[-6:]]
            if item == b"Tj" and stack:
                show(stack[-1])
            elif item == b"TJ" and stack and type(stack[-1]) is list:
                for x in stack[-1]:
                    if type(x) in (int, float):
                        now = times((1, 0, 0, 1, -x / 1000 * size * scale, 0), now)
                    else:
                        show(x)
            elif item in (b"Td", b"TD") and len(n) > 1:
                line = now = times((1, 0, 0, 1, n[-2], n[-1]), line)
                lead = -n[-1] if item == b"TD" else lead
            elif item == b"Tm" and len(n) == 6:
                line = now = tuple(n)
            elif item in (b"T*", b"'", b'"'):
                line = now = times((1, 0, 0, 1, 0, -lead), line)
                if item != b"T*" and stack:
                    show(stack[-1])
            elif item == b"BT":
                line = now = (1, 0, 0, 1, 0, 0)
            elif item == b"Tf" and len(stack) > 1:
                font = pdf.font(pdf.of(resources.get("Font")).get(stack[-2]))
                size = n[-1]
            elif item == b"TL" and n:
                lead = n[-1]
            elif item == b"Tc" and n:
                gap = n[-1]
            elif item == b"Tw" and n:
                wide = n[-1]
            elif item == b"Tz" and n:
                scale = n[-1] / 100
            elif item == b"cm" and len(n) == 6:
                matrix = times(tuple(n), matrix)
            elif item == b"q" and len(saved) < 500:
                saved.append((matrix, font, size, lead, gap, wide, scale))
            elif item == b"Q" and saved:
                matrix, font, size, lead, gap, wide, scale = saved.pop()
            elif item == b"ID":  # a small picture inside the commands
                m = re.compile(rb"[" + SPACE + rb"]EI(?=[" + SPACE + rb"]|$)").search(data, at)
                at = m.end() if m else len(data)
            elif item == b"Do" and stack:
                x = pdf.of(pdf.of(resources.get("XObject")).get(stack[-1]) if isinstance(stack[-1], str) else None)
                if x.get("Subtype") == "Image":
                    self.pictures.append(x)
                elif x.get("Subtype") == "Form" and depth < 6:
                    m = [number(pdf.get(v)) for v in pdf.of(x.get("Matrix"), list)]
                    self.run(pdf.data(x), pdf.of(x["Resources"]) if "Resources" in x else resources, times(tuple(m), matrix) if len(m) == 6 else matrix, depth + 1)
            stack.clear()
        return self
