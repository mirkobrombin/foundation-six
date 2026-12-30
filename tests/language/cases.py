#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Writes the cases for tests/commands from the test programs of the language: each program that was built has to
print what the file with its name and .out says, and to end with 0.

    cases.py FOLDER OUTPUT PROGRAMS"""

import os
import sys


def field(value):
    if isinstance(value, int):
        value = str(value)
    if isinstance(value, str):
        value = value.encode()
    return str(len(value)).encode() + b":" + value


def main():
    folder, output, programs = sys.argv[1:]
    parts = [field("tree"), field(0)]
    for number, name in enumerate(sorted(os.listdir(programs))):
        with open(os.path.join(folder, name + ".out"), "rb") as file:
            wanted = file.read()
        parts += [field("case"), field(number), field(""), field("null"), field(""), field(0), field("")]
        parts += [field("other"), field("other"), field(1), field(name), field(0)]
        parts += [field(0), field(wanted), field(""), field(0)]
        print(number, name)
    parts.append(field("end"))
    with open(output, "wb") as file:
        file.write(b"".join(parts))


main()
