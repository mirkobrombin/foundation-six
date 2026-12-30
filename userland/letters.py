#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Writes letters_six.fn: what kind each character is, how many columns it takes, and its upper and lower form.

    letters.py > letters_six.fn

It asks the C library of the Linux on which it runs, for the language C.UTF-8, so that a command gives the same
answers on both systems. Runs of characters of one kind become one letter for the kind and digits for how many."""

import ctypes
import itertools

LAST = 0x110000
KINDS = ["alnum", "alpha", "blank", "cntrl", "digit", "graph", "lower", "print", "punct", "space", "upper", "xdigit"]
FIRST_DIGIT, BASE = 35, 40


def ask():
    library = ctypes.CDLL(None)
    library.newlocale.restype = ctypes.c_void_p
    library.newlocale.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p]
    language = library.newlocale(8127, b"C.UTF-8", None)
    if not language:
        raise SystemExit("this Linux has no language C.UTF-8")
    library.uselocale.argtypes = [ctypes.c_void_p]
    library.uselocale(language)
    library.wctype.restype = ctypes.c_ulong
    library.iswctype.argtypes = [ctypes.c_uint, ctypes.c_ulong]
    for name in ("towupper", "towlower"):
        getattr(library, name).restype = ctypes.c_uint
        getattr(library, name).argtypes = [ctypes.c_uint]
    kinds = [library.wctype(name.encode()) for name in KINDS]
    rows = []
    for code in range(LAST):
        bits = sum(1 << place for place, kind in enumerate(kinds) if library.iswctype(code, kind))
        rows.append(((bits, library.wcwidth(code)), library.towupper(code), library.towlower(code)))
    return rows


def digits(number):
    text = ""
    while number:
        text = chr(FIRST_DIGIT + number % BASE) + text
        number //= BASE
    return text


def number_at(text, place):
    value = 0
    while place < len(text) and FIRST_DIGIT <= ord(text[place]) < FIRST_DIGIT + BASE:
        value = value * BASE + ord(text[place]) - FIRST_DIGIT
        place += 1
    return value, place


def pack_kinds(rows):
    runs = [(kind, len(list(group))) for kind, group in itertools.groupby(row[0] for row in rows)]
    names = {kind: chr(97 + place) for place, kind in enumerate(sorted({kind for kind, _ in runs}))}
    text, at = "", 0
    while at < len(runs):
        kind, size = runs[at]
        end = at
        if size == 1 and at + 1 < len(runs):
            pair = [(kind, 1), (runs[at + 1][0], 1)]
            while runs[end:end + 2] == pair:
                end += 2
        if end - at >= 4:
            text += "z" + names[kind] + names[runs[at + 1][0]] + digits((end - at) // 2)
            at = end
        else:
            text += names[kind] + (digits(size) if size > 1 else "")
            at += 1
    return names, text


def unpack_kinds(names, text):
    kinds = {name: kind for kind, name in names.items()}
    found, place = [], 0
    while place < len(text):
        if text[place] == "z":
            pair = [kinds[text[place + 1]], kinds[text[place + 2]]]
            count, place = number_at(text, place + 3)
            found += pair * count
        else:
            kind = kinds[text[place]]
            count, place = number_at(text, place + 1)
            found += [kind] * max(count, 1)
    return found


def pack_forms(rows, which):
    """Runs of characters whose other form is equally far away: a letter for the step and the direction, how far the
    run begins behind the last one, x and how many when there are more than one, y and the distance."""
    changed = [(code, row[which] - code) for code, row in enumerate(rows) if row[which] != code]
    text, at, last = "", 0, 0
    while at < len(changed):
        code, away = changed[at]
        best, step = 1, 1
        for wide in (1, 2):
            count = 1
            while at + count < len(changed) and changed[at + count] == (code + wide * count, away):
                count += 1
            if count > best:
                best, step = count, wide
        text += "abcd"[(step - 1) + (2 if away < 0 else 0)] + digits(code - last)
        text += ("x" + digits(best) if best > 1 else "") + "y" + digits(abs(away))
        last = code + step * (best - 1)
        at += best
    return text


def unpack_forms(text):
    found, place, last = {}, 0, 0
    while place < len(text):
        how = "abcd".index(text[place])
        gap, place = number_at(text, place + 1)
        count = 1
        if text[place] == "x":
            count, place = number_at(text, place + 1)
        away, place = number_at(text, place + 1)
        for turn in range(count):
            code = last + gap + turn * (how % 2 + 1)
            found[code] = code + (-away if how >= 2 else away)
        last = code
    return found


def constant(name, text):
    lines = [text[at:at + 100] for at in range(0, len(text), 100)]
    body = "".join(f'        "{line}"{"," if place + 1 < len(lines) else ""}\n' for place, line in enumerate(lines))
    return f"@target(six)\nfn {name}() [{len(lines)}]String {{\n    [\n{body}    ]\n}}\n"


def main():
    rows = ask()
    names, kinds = pack_kinds(rows)
    upper, lower = pack_forms(rows, 1), pack_forms(rows, 2)
    assert unpack_kinds(names, kinds) == [row[0] for row in rows]
    for text, which in ((upper, 1), (lower, 2)):
        assert unpack_forms(text) == {code: row[which] for code, row in enumerate(rows) if row[which] != code}
    print("// SPDX-License-Identifier: MPL-2.0\npackage userland.kernel\n")
    print("// What Unicode says about the characters. Written by letters.py, which also says how to read it.\n")
    print("// For each letter of the runs the kinds as bits, from the third bit on, and in the first two the columns plus one.")
    pairs = [kind for kind, _ in sorted(names.items(), key=lambda pair: pair[1])]
    print(f"@target(six)\nfn meanings() [{len(pairs)}]u32 {{\n    [")
    values = [str(bits << 2 | width + 1) for bits, width in pairs]
    for at in range(0, len(values), 12):
        print("        " + ", ".join(values[at:at + 12]) + ("," if at + 12 < len(values) else ""))
    print("    ]\n}\n")
    print(constant("kindRuns", kinds))
    print(constant("upperRuns", upper))
    print(constant("lowerRuns", lower), end="")


if __name__ == "__main__":
    main()
