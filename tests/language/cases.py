#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Writes the cases for tests/commands from the test programs of the language: each program that was built has to
print what the file with its name and .out says, and to end with 0. Some read the files in fixtures.

    cases.py FOLDER OUTPUT PROGRAMS"""

import os
import stat
import sys

WORDS = {
    "main-arguments": ["alpha", "two words"],
    "filesystem-lines": ["fs/lines.jsonl"],
    "filesystem-read-text": ["fs/lines.jsonl"],
    "time-filesystem": ["fs/lines.jsonl"],
    "filesystem-directory": ["fs"],
    "plugin-wasm-discovery": ["wasm-discovery"],
    "package-primitives": ["/work"],
    "cpio": ["fs", "cpio-output"],
    "process-pty": ["/usr/bin/helper"],
    "process-stream": ["/usr/bin/helper"],
}
VARIABLES = {"environment": ["FOUNDATION_ENV_TEST=foundation env value"]}
# Programs that leave files, which no other one may see.
CHANGES = {"cpio"}


def field(value):
    if isinstance(value, int):
        value = str(value)
    if isinstance(value, str):
        value = value.encode()
    return str(len(value)).encode() + b":" + value


def files(root):
    """What the programs read, as the folder in which each of them begins."""
    found = [[field("."), field(stat.S_IFDIR | 0o755), field(1700000001), field(0), field("")]]
    for top in ("fs", "wasm-discovery"):
        for folder, folders, names in os.walk(os.path.join(root, top)):
            folders.sort()
            path = os.path.relpath(folder, root)
            found.append([field(path), field(stat.S_IFDIR | 0o755), field(1700000001), field(0), field("")])
            for name in sorted(names):
                with open(os.path.join(folder, name), "rb") as file:
                    content = file.read()
                facts = [field(stat.S_IFREG | 0o644), field(1700000001), field(0), field(content)]
                found.append([field(os.path.join(path, name))] + facts)
    return found


def main():
    folder, output, programs = sys.argv[1:]
    places = files(os.path.join(folder, "../../fixtures"))
    tree = [field("tree"), field(0), field(len(places))] + [part for place in places for part in place]
    parts = tree[:]
    for number, name in enumerate(sorted(os.listdir(programs))):
        with open(os.path.join(folder, name + ".out"), "rb") as file:
            wanted = file.read()
        errors = os.path.join(folder, name + ".err")
        if os.path.exists(errors):
            with open(errors, "rb") as file:
                errors = file.read()
        else:
            errors = b""
        words, variables = WORDS.get(name, []), VARIABLES.get(name, [])
        parts += [field("case"), field(number), field(""), field("null"), field(""), field(0), field("")]
        parts += [field("other"), field("other"), field(1 + len(words)), field(name)]
        parts += [field(word) for word in words]
        parts += [field(len(variables))] + [field(variable) for variable in variables]
        parts += [field(0), field(wanted), field(errors), field(0)]
        if name in CHANGES:
            parts += tree
        print(number, name)
    parts.append(field("end"))
    with open(output, "wb") as file:
        file.write(b"".join(parts))


main()
