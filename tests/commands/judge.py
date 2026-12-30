#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Reads what the test of the commands said on SIX and sorts the differences to Linux.

    judge.py CASES.json OUTPUT

A difference that must be there gets its reason, and all others are shown. The exit code is 0 when there are none."""

import collections
import json
import re
import sys


def text_of(value):
    return bytes.fromhex(value)


MODE = re.compile(rb"[dlcbps-][rwxsStT-]{9}")
SIZE = re.compile(rb"[0-9]+[0-9.,']*[KMGTkmgt]?i?B?|\?")
CLOCK = re.compile(rb"\d+:\d+")
MONTH = re.compile(rb"[A-Z][a-z]{2}")


def rows(value):
    """The lines as words, with the codes for colors as words of their own. Spaces between columns depend on the
    longest number, so they do not count."""
    found = []
    for line in re.split(rb"[\n\0]", value):
        row = re.findall(rb"\x1b\[[0-9;]*[mK]|[^\s\x1b]+|\x1b", line)
        # The folder above the one of the test, and places in an output that has other sizes in it.
        if row and row[-1] != b".." and not row[0].startswith(b"//"):
            found.append(row)
    return found


def alike(left, right, options, may_time):
    """Whether two lines differ only in numbers that belong to the disk: those of files, the blocks that they take,
    the sizes of folders, and what all of them take together."""
    if left == right:
        return True
    if len(left) != len(right):
        return False
    mode = next((place for place, word in enumerate(left) if MODE.fullmatch(word)), None)
    counts = re.search(rb"(^| )-[a-zA-Z0-9]*[is]|--(inode|size|bl)", options)
    for place, (one, other) in enumerate(zip(left, right)):
        if one == other or may_time and mode is not None and CLOCK.fullmatch(one) and CLOCK.fullmatch(other):
            continue
        if not (SIZE.fullmatch(one) and SIZE.fullmatch(other)):
            return False
        # The devices of the recorded Linux belong to nobody, since the test had a space of users of its own.
        if mode is not None and left[mode][:1] == b"c" and other == b"65534":
            continue
        if left[0] == b"total" and place == 1:
            continue
        if counts and (mode is None or place < mode):
            continue
        in_folder = mode is not None and left[mode][:1] == b"d"
        if in_folder and place > mode + 1 and not re.search(rb":", one):
            # Its size stands before the time.
            if place + 1 < len(left) and (MONTH.fullmatch(left[place + 1]) or left[place + 1] == b"?" or b"-" in left[place + 1] or b"+" in options):
                continue
        return False
    return True


def same(value, wanted, options, may_time=False):
    return len(value) == len(wanted) and all(alike(a, b, options, may_time) for a, b in zip(value, wanted))


def reason(case, got):
    """Why the two systems cannot give the same here, or nothing."""
    words = [text_of(word) for word in case["words"]]
    if any(word.startswith(b"/proc/") and not word.startswith(b"/proc/self/fd") for word in words):
        return "reads a file that only Linux has"
    if " & " in case["line"]:
        return "another command was at work at the same time"
    language = [name for name in case["variables"] if re.match(r"(LC_[A-Z]*|LANG)=.*\.(UTF-8|utf8)$", name)]
    if any("=C." not in name for name in language):
        return "a language that the recorded Linux did not have, and that has the letters of UTF-8 here"
    options = b" ".join(word for word in words if word.startswith(b"-"))
    if case["name"] == "sort" and set(got) == {"out"} and re.search(rb"(^| )-[a-zA-Z]*R|random", options):
        if sorted(got["out"][1].split(b"\n")) == sorted(text_of(case["out"]).split(b"\n")):
            return "chance decides"
    if case["name"] == "grep" and set(got) <= {"out", "errors"} and re.search(rb"(^| )-[a-zA-Z]*[rR]", options):
        both = [(got[part][1], text_of(case[part])) for part in got]
        if all(sorted(one.split(b"\n")) == sorted(other.split(b"\n")) for one, other in both):
            return "another file system has another order in its folders"
    if case["name"] == "ls" and set(got) == {"out"}:
        value, wanted = rows(got["out"][1]), rows(text_of(case["out"]))
        if same(value, wanted, options):
            return "another file system has other numbers and sizes"
        if any(word == b"/" or word.startswith((b"/dev", b"/etc/")) for word in words):
            return "a file that belongs to the system and not to the test"
        by_name = lambda row: row[-1:] + row
        value, wanted = sorted(value, key=by_name), sorted(wanted, key=by_name)
        if re.search(rb"(^| )-[a-zA-Z]*[fU]|sort=none", options) and same(value, wanted, options, b"c" in options):
            return "another file system has another order in its folders"
        if re.search(rb"(^| )-[a-zA-Z]*c|ctime|status|birth|creation", options) and same(value, wanted, options, True):
            return "the time of the last change is the one of the test"
    return None


def main():
    with open(sys.argv[1]) as file:
        cases = json.load(file)
    got = collections.defaultdict(dict)
    total = None
    with open(sys.argv[2], "rb") as file:
        for line in file.read().replace(b"\r", b"").split(b"\n"):
            found = re.match(rb"got (\d+) (\S+) (\d+) ([0-9a-f]*)", line)
            if found:
                got[int(found[1])][found[2].decode()] = (int(found[3]), bytes.fromhex(found[4].decode()))
            found = re.match(rb"commands: (\d+) of (\d+) give", line)
            if found:
                total = int(found[1]), int(found[2])
    if total is None:
        print("the test did not come to its end")
        sys.exit(1)
    reasons, wrong, names = collections.Counter(), 0, collections.Counter()
    for number, parts in sorted(got.items()):
        case = cases[number - 1]
        why = reason(case, parts)
        if why:
            reasons[why] += 1
            continue
        wrong += 1
        names[case["name"]] += 1
        print(f"--- {number}: {case['line'][-160:]}")
        print("   ", case["name"], *[repr(text_of(word))[1:] for word in case["words"]], case["input"][:3])
        for part, (size, value) in parts.items():
            wanted = {"out": text_of(case["out"]), "errors": text_of(case["errors"]), "code": case["code"]}.get(part, "?")
            if part == "code":
                print(f"    code {size}, on Linux {wanted}")
            elif isinstance(wanted, bytes):
                place = next((i for i, (a, b) in enumerate(zip(value, wanted)) if a != b), min(len(value), len(wanted)))
                start = max(0, place - 40)
                print(f"    {part} from byte {start}: {value[start:place + 60]!r}\n        on Linux: {wanted[start:place + 60]!r}")
            else:
                print(f"    {part}: {size} bytes {value[:80]!r}")
    for why, count in reasons.items():
        print(f"{count} differ and must: {why}")
    print(f"{total[1]} starts, {total[1] - len(got)} the same, {sum(reasons.values())} differ for a reason, {wrong} wrong", dict(names) or "")
    sys.exit(1 if wrong else 0)


main()
