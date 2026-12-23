"""Text of PDF files, and the pictures of scanned pages, without any library. Objects are read one at a time from the disk."""
import base64
import re
import struct
import zlib

from extract import Unreadable
from glyphs import cmap, letters
from pdf_text import SPACE, End, Reader, Ref, number, value

MAX_OBJECTS, MAX_PAGES, MAX_STREAM, MAX_OBJECT = 200_000, 3000, 20_000_000, 2_000_000
SCAN_PAGES, MAX_PICTURE = 8, 3_000_000
MARK = re.compile(rb"(?<!\d)(\d{1,8})[" + SPACE + rb"]{1,4}\d{1,5}[" + SPACE + rb"]{1,4}obj(?![a-z])|/ObjStm|/Encrypt(?=[" + SPACE + rb"/<\d])|/Root[" + SPACE
                  + rb"]{1,4}(\d{1,8})[" + SPACE + rb"]")


ASCII = ("ASCII85Decode", "A85", "ASCIIHexDecode", "AHx")


def from_ascii(data, how):
    data = b"".join(data.split())
    try:
        if how in ASCII[:2]:
            return base64.a85decode(data.partition(b"~>")[0])
        digits = data.partition(b">")[0]
        return bytes.fromhex((digits + b"0" * (len(digits) % 2)).decode())
    except ValueError:
        return b""


class Pdf:
    def __init__(self, file, out):
        self.file, self.out = file, out
        self.at, self.packed, self.kept, self.fonts, self.root = {}, {}, {}, {}, None
        self.odd = self.seen = 0
        self.index()

    def index(self):
        """Finds every object by reading the file once: works even when its own index is broken."""
        before, base, now, packs = b"", 0, None, []
        self.file.seek(0)
        while piece := self.file.read(1 << 20):
            if not self.out.spend(0):
                raise Unreadable("file_big")
            data = before + piece
            for m in MARK.finditer(data):
                if m.end() <= len(before) or (m.end() > len(data) - 40 and len(piece) == 1 << 20):
                    continue  # seen already, or seen whole in the next piece
                if m[1]:
                    now = int(m[1])
                    self.at[now] = base + m.start()
                    if len(self.at) > MAX_OBJECTS:
                        raise Unreadable("file_big")
                elif m[2]:
                    self.root = Ref(m[2])
                elif m[0] == b"/ObjStm" and now is not None:
                    packs.append((now, self.at[now]))
                elif m[0] == b"/Encrypt":
                    raise Unreadable("file_locked")
            before, base = data[-80:], base + len(data) - min(80, len(data))
        for pack, place in packs:
            if self.at.get(pack) != place:
                continue
            try:
                info, data = self.pack(pack)
                heads = [int(x) for x in data[:number(info.get("First"))].split()]
            except (ValueError, TypeError):
                continue
            for n, start in zip(heads[::2], heads[1::2]):
                if self.at.get(n, -1) < place and len(self.packed) < MAX_OBJECTS:
                    self.at.pop(n, None)
                    self.packed[n] = pack, number(info.get("First")) + start

    def pack(self, n):
        if n not in self.kept:
            info = self.load(n)
            if len(self.kept) > 3:
                self.kept.pop(next(iter(self.kept)))
            self.kept[n] = info, self.data(info)
        return self.kept[n]

    def load(self, n):
        """The object number n, or None. A stream comes as its dictionary, with its place in 'at'."""
        try:
            if n in self.packed:
                pack, start = self.packed[n]
                return value(self.pack(pack)[1], start)[0]
            if n not in self.at:
                return None
            place, size = self.at[n], 4096
            while True:
                self.file.seek(place)
                raw = self.file.read(size)
                if b"endobj" in raw or b"stream" in raw or len(raw) < size or size > MAX_OBJECT:
                    break
                size *= 4
            found, end = value(raw, raw.index(b"obj") + 3)
            follows = re.compile(rb"[" + SPACE + rb"]*stream(\r\n|\n|\r)").match(raw, end)
            if type(found) is dict and follows:
                found["at"] = place + follows.end()
            return found
        except (End, ValueError, RecursionError):
            return None

    def get(self, x):
        for _ in range(10):
            if type(x) is not Ref:
                return x
            x = self.load(int(x))
        return None

    def of(self, x, kind=dict):
        x = self.get(x)
        return x if isinstance(x, kind) else kind()

    def filters(self, info):
        f = self.get(info.get("Filter"))
        return [str(self.get(x)) for x in f] if type(f) is list else [str(f)] if f else []

    def raw(self, info, limit=MAX_STREAM):
        if "at" not in info:
            return b""
        size = number(self.get(info.get("Length")))
        self.file.seek(info["at"])
        data = self.file.read(min(size, limit) + 20) if size > 0 else b""
        if size > 0 and (size > limit or b"endstream" in data[size:]):
            return data[:size]
        self.file.seek(info["at"])
        return self.file.read(limit).partition(b"endstream")[0]  # its size is wrong in the file

    def data(self, info):
        data = self.raw(info)
        for f in self.filters(info):
            if f in ("FlateDecode", "Fl"):
                try:
                    data = zlib.decompressobj().decompress(data, MAX_STREAM)
                except zlib.error:
                    try:
                        data = zlib.decompressobj(-15).decompress(data[2:], MAX_STREAM)
                    except zlib.error:
                        return b""
            elif f in ASCII:
                data = from_ascii(data, f)
            else:
                return b""
            self.out.spend(len(data))
        return data

    # ---- pages

    def pages(self):
        """(page, its resources), in order."""
        root = self.of(self.root)
        if root.get("Type") != "Catalog":  # a broken file: look for it
            root = next((o for o in (self.load(n) for n in [*self.at, *self.packed][:20_000]) if type(o) is dict and o.get("Type") == "Catalog"), {})
        todo, seen, count = [(root.get("Pages"), {})], set(), 0
        while todo and count < MAX_PAGES:
            ref, inherited = todo.pop()
            node = self.of(ref)
            if type(ref) is Ref:
                if ref in seen:
                    continue
                seen.add(ref)
            resources = self.of(node["Resources"]) if "Resources" in node else inherited
            kids = self.get(node.get("Kids"))
            if type(kids) is list:
                todo.extend((k, resources) for k in reversed(kids[:MAX_PAGES]))
            elif node:
                count += 1
                yield node, resources

    def read(self):
        """Writes the text to `out`. Returns the pictures of the pages that are only a picture: [dictionary], and how many could not be used."""
        scans, lost = [], 0
        for n, (page, resources) in enumerate(self.pages(), 1):
            if self.out.full or not self.out.spend(0):
                self.out.full = True
                break
            contents = self.get(page.get("Contents"))
            data = b"\n".join(self.data(self.of(c)) for c in (contents if type(contents) is list else [contents]))
            pictures = []
            text = Reader(self, pictures).run(data, resources).text()
            if len(text.strip()) < 40 and pictures:
                biggest = max(pictures, key=lambda i: number(self.get(i.get("Width"))) * number(self.get(i.get("Height"))))
                if number(self.get(biggest.get("Width"))) >= 500:
                    if len(scans) < SCAN_PAGES:
                        scans.append((n, biggest))
                    else:
                        lost += 1
            if text.strip():
                self.out.add(f"\n[page {n}]\n{text}\n")
        return scans, lost

    def font(self, ref):
        key = int(ref) if type(ref) is Ref else None
        if key is not None and key in self.fonts:
            return self.fonts[key]
        info = self.of(ref)
        double, codes, widths = info.get("Subtype") == "Type0", {}, {}
        if "ToUnicode" in info:
            codes = cmap(self.data(self.of(info["ToUnicode"]))[:2_000_000])
        if double:
            below = self.of((self.of(info.get("DescendantFonts"), list) or [None])[0])
            default, w, i = number(self.get(below.get("DW", 1000))), self.of(below.get("W"), list), 0
            while i + 1 < len(w):  # either: first [widths], or: first last width
                a, b = number(self.get(w[i])), self.get(w[i + 1])
                if type(b) is list:
                    widths.update((a + k, number(x)) for k, x in enumerate(b[:70_000]))
                    i += 2
                else:
                    if i + 2 < len(w) and type(b) is int:
                        widths.update(dict.fromkeys(range(a, min(b, a + 70_000) + 1), number(self.get(w[i + 2]))))
                    i += 3
        else:
            default, first = 500, number(self.get(info.get("FirstChar")))
            widths = {first + k: number(self.get(x)) for k, x in enumerate(self.of(info.get("Widths"), list)[:256])}
            if info.get("Subtype") == "Type3":
                scale = number((self.of(info.get("FontMatrix"), list) or [0.001])[0]) * 1000
                widths = {k: v * scale for k, v in widths.items()}
            encoding = self.get(info.get("Encoding"))
            changes = self.of(encoding.get("Differences"), list) if type(encoding) is dict else []
            codes = {**letters(str(encoding.get("BaseEncoding")) if type(encoding) is dict else str(encoding), changes), **codes}
        made = double, codes, widths, default
        if key is not None:
            if len(self.fonts) > 60:
                self.fonts.clear()
            self.fonts[key] = made
        return made

    def picture(self, info):
        """The bytes of a scanned page as JPEG or PNG, or None when it is in a format that AIs do not take."""
        filters, get = self.filters(info), lambda k: self.get(info.get(k))
        data = self.raw(info)
        if filters and filters[0] in ASCII:
            data, filters = from_ascii(data, filters[0]), filters[1:]
        if filters[-1:] in (["DCTDecode"], ["DCT"]):
            try:
                data = zlib.decompressobj().decompress(data, MAX_PICTURE + 1) if filters[:-1] == ["FlateDecode"] else data
            except zlib.error:
                return None
            return data if data[:2] == b"\xff\xd8" and len(data) <= MAX_PICTURE else None
        space, bits, wide, high = get("ColorSpace"), get("BitsPerComponent"), number(get("Width")), number(get("Height"))
        if type(space) is list and space and self.get(space[0]) == "ICCBased":
            space = {1: "DeviceGray", 3: "DeviceRGB"}.get(self.get(self.of(space[1]).get("N")))
        parts = {"DeviceGray": 1, "DeviceRGB": 3, "CalGray": 1, "CalRGB": 3}.get(space if isinstance(space, str) else "")
        if filters not in (["FlateDecode"], []) or not parts or bits not in (1, 8) or not 0 < wide * high <= 40_000_000 or self.of(info.get("DecodeParms")).get("Predictor", 1) != 1:
            return None
        line, unpack, pack, out, rest = (wide * parts * bits + 7) // 8, zlib.decompressobj(), zlib.compressobj(6), [], data
        waiting = b""
        try:
            while rest or waiting:  # a PNG is the same data with a zero before each line
                more = unpack.decompress(rest, 1 << 20) if filters else rest
                rest = unpack.unconsumed_tail if filters else b""
                waiting += more
                whole = len(waiting) // line
                out.append(pack.compress(b"".join(b"\0" + waiting[i * line:(i + 1) * line] for i in range(whole))))
                waiting = waiting[whole * line:]
                if not more or not self.out.spend(len(more)) or sum(map(len, out)) > MAX_PICTURE:
                    break
        except zlib.error:
            return None
        chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        body = b"".join(out) + pack.flush()
        return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", wide, high, bits, 2 if parts == 3 else 0, 0, 0, 0)) + chunk(
            b"IDAT", body) + chunk(b"IEND", b"") if len(body) <= MAX_PICTURE else None
