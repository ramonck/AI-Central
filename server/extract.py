"""Text of the files people attach: Word, spreadsheets, slides, OpenDocument and plain text. PDFs are in pdf.py.

The files are untrusted: nothing in them runs, and what they may use of memory, time and output is limited.
"""
import codecs
import re
import struct
import time
import zipfile
from datetime import datetime, timedelta
from xml.parsers import expat

MAX_TEXT = 400_000  # characters kept of each file
MAX_OPEN = 200_000_000  # bytes read from inside one file, after decompression
MAX_SECONDS = 25
MAX_INDEX = 2_000_000  # bytes of the list of files inside a zip, which Python loads whole


class Unreadable(Exception):
    """`code` is translated by the page."""

    def __init__(self, code="file_bad"):
        super().__init__(code)
        self.code = code


class Out:
    """What was read so far. When it is full, more text is dropped and `full` is set."""

    def __init__(self):
        self.parts, self.length, self.full, self.until, self.left = [], 0, False, time.monotonic() + MAX_SECONDS, MAX_OPEN

    def add(self, text):
        room = MAX_TEXT - self.length
        self.full = self.full or len(text) > room
        if room > 0 and text:
            self.parts.append(text[:room])
            self.length += len(self.parts[-1])

    def spend(self, size):
        """False when the time or the size allowed for this file is over."""
        self.left -= size
        return self.left > 0 and time.monotonic() < self.until

    def text(self):
        return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+\n", "\n", "".join(self.parts))).replace("\0", "").strip()


def kind_of(start):
    """By content, never by name. A zip is looked into by `office_kind`."""
    if start.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a")) or (start[:4] == b"RIFF" and start[8:12] == b"WEBP"):
        return "image"
    if b"%PDF-" in start[:1024]:
        return "pdf"
    if start.startswith(b"PK\3\4"):
        return "zip"
    if start.startswith(b"\xd0\xcf\x11\xe0") or start.startswith(b"{\\rtf"):  # Office up to 2003, or an Office file with a password
        raise Unreadable("file_old")
    if start[4:8] == b"ftyp":  # a photo of an iPhone that the browser could not convert, or a video
        raise Unreadable("file_photo" if start[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"heim", b"heis", b"avif") else "file_kind")
    if start.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "text"
    odd = sum(b < 9 or 13 < b < 32 for b in start)
    if not start.strip() or b"\0" in start or odd > len(start) / 100:
        raise Unreadable("file_kind" if start.strip() else "file_empty")
    return "text"


def image_type(start):
    return {b"\x89P": "image/png", b"\xff\xd8": "image/jpeg", b"GI": "image/gif"}.get(start[:2], "image/webp")


def plain(file, out):
    raw = file.read(MAX_TEXT * 2)
    code = "utf-16" if raw[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE) else "utf-8-sig"
    try:
        text = codecs.getincrementaldecoder(code)().decode(raw)  # the end may be cut in the middle of a letter
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
    out.add(text.replace("\r\n", "\n"))
    out.full = out.full or bool(file.read(1))


# ---- zip files with XML


def open_zip(file):
    size = file.seek(0, 2)
    file.seek(max(0, size - 65_600))
    end = file.read()
    for m in re.finditer(b"PK\5\6", end):  # look before Python loads the whole index
        if len(end) >= m.start() + 16 and struct.unpack_from("<I", end, m.start() + 12)[0] > MAX_INDEX:
            raise Unreadable()
    file.seek(0)
    try:
        return zipfile.ZipFile(file)
    except (zipfile.BadZipFile, ValueError, OSError, NotImplementedError, struct.error):
        raise Unreadable() from None


def office_kind(z):
    names = set(z.namelist())
    for name, kind in (("word/document.xml", "word"), ("xl/workbook.xml", "sheet"), ("ppt/presentation.xml", "slides")):
        if name in names:
            return kind
    if "content.xml" in names and "mimetype" in names:
        return "sheet" if "spreadsheet" in z.read("mimetype")[:200].decode("latin-1") else "word"
    raise Unreadable("file_kind")


def xml(z, name, out, start=None, end=None, text=None):
    """Reads one XML file inside the zip in pieces. Tags come without their namespace. True when it was read to the end."""
    parser = expat.ParserCreate(namespace_separator=" ")
    plain_name = lambda tag: tag.rsplit(" ", 1)[-1]

    def refuse(*_):
        raise Unreadable()
    parser.StartDoctypeDeclHandler = refuse  # Office never writes one; it is how XML bombs and outside addresses get in
    if start:
        parser.StartElementHandler = lambda tag, attributes: start(plain_name(tag), {plain_name(k): v for k, v in attributes.items()})
    if end:
        parser.EndElementHandler = lambda tag: end(plain_name(tag))
    if text:
        parser.CharacterDataHandler = text
    try:
        with z.open(name) as f:
            while piece := f.read(65536):
                if not out.spend(len(piece)):
                    return False
                parser.Parse(piece)
            parser.Parse(b"", True)
    except (expat.ExpatError, zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, KeyError, ValueError) as e:
        raise Unreadable("file_locked" if "encrypted" in str(e) else "file_bad") from None
    except Exception as e:
        if type(e).__name__ in ("error", "LZMAError"):  # zlib, lzma
            raise Unreadable() from None
        raise
    return True


def words(z, names, out, title=""):
    """Paragraphs of Word, slides and OpenDocument text."""
    state, open_document = {"in": 0, "skip": 0, "cell": 0}, names == ["content.xml"]

    def start(tag, _):
        if tag == "Fallback":  # a second copy of a text box
            state["skip"] += 1
        elif tag == "body":
            state["in"] += open_document
        elif tag == "t":
            state["in"] += 1
        elif tag in ("tab", "s"):
            say(" ")
        elif tag in ("br", "cr", "line-break"):
            say("\n")
        elif tag in ("tc", "table-cell"):
            state["cell"] += 1

    def end(tag):
        if tag == "Fallback":
            state["skip"] -= 1
        elif tag == "t" or (tag == "body" and open_document):
            state["in"] -= 1
        elif tag in ("p", "h"):
            say(" " if state["cell"] else "\n")
        elif tag in ("tc", "table-cell"):
            state["cell"] -= 1
            say("| ")
        elif tag in ("tr", "table-row"):
            say("\n")

    def say(text):
        if not state["skip"]:
            out.add(text)
    for i, name in enumerate(names, 1):
        if out.full:
            break
        if title:
            out.add(f"\n{title} {i}\n")
        xml(z, name, out, start, end, lambda text: say(text) if state["in"] else None)


# ---- spreadsheets

DATE = re.compile(r"[dmyhs]", re.I)


def styles(z, out):
    """How each cell style shows its number: 'date', '%' or None."""
    found, custom, inside = [], {}, []

    def start(tag, a):
        if tag == "numFmt":
            custom[a.get("numFmtId")] = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", a.get("formatCode", ""))
        elif tag == "cellXfs":
            inside.append(1)
        elif tag == "xf" and inside and len(found) < 70_000:
            n = a.get("numFmtId", "0")
            code = custom.get(n, "")
            is_date = DATE.search(code) and "General" not in code if code else n.isdigit() and (14 <= int(n) <= 22 or 45 <= int(n) <= 47)
            found.append("date" if is_date else "%" if "%" in code or n in ("9", "10") else None)

    if "xl/styles.xml" in z.NameToInfo:
        xml(z, "xl/styles.xml", out, start, lambda tag: inside.clear() if tag == "cellXfs" else None)
    return found


def shared_strings(z, out):
    texts, now, state = [], [], {"in": False, "sound": 0, "size": 0}

    def start(tag, _):
        state["in"] = tag == "t"
        state["sound"] += tag == "rPh"  # Japanese reading aid

    def end(tag):
        state["in"] = False
        state["sound"] -= tag == "rPh"
        if tag == "si":
            whole = "".join(now)[:2000] if state["size"] < 4_000_000 and len(texts) < 150_000 else None
            state["size"] += len(whole or "")
            texts.append(whole)
            now.clear()

    if "xl/sharedStrings.xml" in z.NameToInfo:
        xml(z, "xl/sharedStrings.xml", out, start, end, lambda s: now.append(s) if state["in"] and not state["sound"] else None)
    return texts


def shown(raw, look, base):
    """A number the way the person sees it."""
    try:
        n = float(raw)
        if look == "date":
            at = base + timedelta(seconds=round(n * 86400))
            return at.strftime("%H:%M" if n < 1 else "%Y-%m-%d %H:%M" if n % 1 else "%Y-%m-%d"), None
        if look == "%":
            return f"{n * 100:.10g}%", n
        return raw if re.fullmatch(r"-?\d+", raw) else f"{n:.15g}", n
    except (ValueError, OverflowError):
        return raw, None


def column(ref):
    n = 0
    for c in ref:
        if not c.isalpha():
            break
        n = n * 26 + ord(c.upper()) - 64
        if n > 20_000:
            break
    return n - 1


def sheet(z, name, title, looks, texts, base, out):
    """One sheet as lines with tabs. The totals cover the whole sheet, even when its lines do not fit."""
    lines, row, cell, columns, heads, count = Out(), {}, {}, {}, {}, [0]
    lines.length = min(out.length, MAX_TEXT)

    def start(tag, a):
        if tag == "row":
            row.clear()
        elif tag == "c":
            cell.clear()
            at = column(a.get("r", ""))
            cell.update(at=at if at >= 0 else max(row, default=-1) + 1, kind=a.get("t", "n"), look=a.get("s", ""), value="")
        cell["in"] = tag in ("v", "t")

    def text(s):
        if cell.get("in") and len(cell["value"]) < 2000:
            cell["value"] += s

    def end(tag):
        cell["in"] = False
        if tag == "c" and cell["value"] and cell["at"] < 200:
            value, number, kind = cell["value"], None, cell["kind"]
            if kind == "s":
                value = texts[int(value)] if value.isdigit() and int(value) < len(texts) else ""
                value = "(text too long to show)" if value is None else value
            elif kind == "b":
                value = "TRUE" if value == "1" else "FALSE"
            elif kind == "n":
                look = int(cell["look"]) if cell["look"].isdigit() else 0
                value, number = shown(value, looks[look] if look < len(looks) else None, base)
            row[cell["at"]] = " ".join(value.split())
            if count[0] == 0 or number is None:
                heads.setdefault(cell["at"], row[cell["at"]][:60])
            if number is not None:
                n, total, low, high = columns.get(cell["at"], (0, 0, number, number))
                columns[cell["at"]] = n + 1, total + number, min(low, number), max(high, number)
        elif tag == "row" and row:
            count[0] += 1
            lines.add("\t".join(row.get(i, "") for i in range(max(row) + 1)) + "\n")

    whole = xml(z, name, out, start, end, text)
    out.add(f"\n## {title} ({count[0]} rows)\n" if whole else f"\n## {title}\n")
    if whole and count[0] > 3:
        sums = [f"{heads.get(i) or 'column ' + str(i + 1)}: {n} numbers, sum {total:.12g}, min {low:.12g}, max {high:.12g}"
                for i, (n, total, low, high) in sorted(columns.items())[:40] if n > 2]
        if sums:
            out.add("Calculated over all rows (a total row in the sheet counts too): " + "; ".join(sums) + "\n")
    out.add("".join(lines.parts))
    out.full = out.full or lines.full or not whole


def workbook(z, out):
    sheets, targets, old = [], {}, []

    def book(tag, a):
        if tag == "sheet":
            sheets.append((a.get("name", ""), a.get("id"), a.get("state", "visible") != "visible"))
        elif tag == "workbookPr" and a.get("date1904") in ("1", "true"):
            old.append(1)
    xml(z, "xl/workbook.xml", out, book)
    if "xl/_rels/workbook.xml.rels" in z.NameToInfo:
        xml(z, "xl/_rels/workbook.xml.rels", out, lambda tag, a: targets.update({a.get("Id"): a.get("Target", "")}) if tag == "Relationship" else None)
    looks, texts = styles(z, out), shared_strings(z, out)
    base = datetime(1904, 1, 1) if old else datetime(1899, 12, 30)
    for title, link, hidden in sheets[:100]:
        target = targets.get(link, "")
        path = target.lstrip("/") if target.startswith("/") else "xl/" + target
        if path in z.NameToInfo and "worksheets" in path:
            sheet(z, path, title + (" (hidden)" if hidden else ""), looks, texts, base, out)


def office(z, kind, out):
    names = z.namelist()
    if "content.xml" in names:
        return words(z, ["content.xml"], out)
    if kind == "sheet":
        return workbook(z, out)
    if kind == "slides":
        slides = [n for n in names if re.fullmatch(r"ppt/slides/slide\d{1,5}\.xml", n)]
        return words(z, sorted(slides, key=lambda n: int(re.search(r"\d+", n)[0])), out, "Slide")
    words(z, [n for n in ("word/document.xml", "word/footnotes.xml") if n in names], out)
