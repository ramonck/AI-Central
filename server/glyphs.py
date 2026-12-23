"""What the codes of a PDF font mean: from its own table, or from the names of its letters."""
import re
import unicodedata

MARKS = {"acute": "ACUTE", "grave": "GRAVE", "circumflex": "CIRCUMFLEX", "tilde": "TILDE", "dieresis": "DIAERESIS", "cedilla": "CEDILLA",
         "ring": "RING ABOVE", "caron": "CARON"}
SIGNS = dict(zip(
    "space exclam quotedbl numbersign dollar percent ampersand quotesingle parenleft parenright asterisk plus comma hyphen period slash zero one two "
    "three four five six seven eight nine colon semicolon less equal greater question at bracketleft backslash bracketright asciicircum underscore "
    "braceleft bar braceright asciitilde quoteleft quoteright quotedblleft quotedblright bullet endash emdash ellipsis ordfeminine ordmasculine degree "
    "section Euro sterling guillemotleft guillemotright fi fl ff ffi ffl minus multiply germandbls nbspace periodcentered trademark copyright registered".split(),
    list(" !\"#$%&'()*+,-./0123456789:;<=>?@[\\]^_{|}~‘’“”•–—…ªº°§€£«»") + ["fi", "fl", "ff", "ffi", "ffl", "-", "×", "ß", " ", "·", "™", "©", "®"]))
BASES = {"WinAnsiEncoding": "cp1252", "MacRomanEncoding": "mac_roman"}


def letter(name):
    name = name.split(".")[0]
    if len(name) == 1:
        return name
    if name in SIGNS:
        return SIGNS[name]
    m = re.fullmatch(r"uni([0-9A-F]{4})|u([0-9A-F]{4,6})", name)
    try:
        if m:
            return chr(int(m[1] or m[2], 16))
        if name[1:] in MARKS:
            return unicodedata.lookup(f"LATIN {'CAPITAL' if name[0].isupper() else 'SMALL'} LETTER {name[0]} WITH {MARKS[name[1:]]}")
    except (KeyError, ValueError, OverflowError):
        pass
    return None


def letters(base, changes):
    """Codes of a simple font: a known table plus its changes, such as [32 /space /eacute]."""
    table, at = {}, 0
    for c in range(32, 256):
        got = bytes([c]).decode(BASES.get(base, "cp1252"), "ignore")
        if got:
            table[c] = got
    for x in changes[:2000]:
        if type(x) is int:
            at = x
        elif isinstance(x, str):
            table[at] = letter(str(x)) or table.get(at)
            at += 1
    return {k: v for k, v in table.items() if v}


HEX = rb"<\s*([0-9A-Fa-f\s]{1,1000})>"


def cmap(data):
    """The ToUnicode table of a font: {code: text}."""
    table = {}
    code = lambda h: int(b"".join(h.split()) or b"0", 16)

    def said(h, plus=0):
        raw = bytearray.fromhex(b"".join(h.split()).decode().zfill(4))
        if plus and raw:
            raw[-2:] = ((int.from_bytes(raw[-2:], "big") + plus) & 0xFFFF).to_bytes(2, "big")
        return raw.decode("utf-16-be", "ignore")
    try:
        for block in re.findall(rb"beginbfchar(.*?)endbfchar", data, re.S):
            for a, b in re.findall(HEX + rb"\s*" + HEX, block):
                table[code(a)] = said(b)
        for block in re.findall(rb"beginbfrange(.*?)endbfrange", data, re.S):
            for a, b, one, many in re.findall(HEX + rb"\s*" + HEX + rb"\s*(?:" + HEX + rb"|\[([^\]]*)\])", block):
                first, last = code(a), min(code(b), code(a) + 65535)
                if one:
                    table.update((c, said(one, c - first)) for c in range(first, last + 1))
                else:
                    table.update(zip(range(first, last + 1), (said(x) for x in re.findall(HEX, many))))
                if len(table) > 200_000:
                    break
    except ValueError:
        pass
    return table
