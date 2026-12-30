#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Writes, one on a line, the characters on both sides of every place where Unicode has another class or form."""

import sys
import unicodedata


def facts(code):
    letter = chr(code)
    return unicodedata.category(letter), unicodedata.east_asian_width(letter) in "WF", letter.upper() == letter, letter.lower() == letter


last = None
for number in range(1, 0x110000):
    if 0xD800 <= number <= 0xDFFF or number == 10:
        continue
    now = facts(number)
    if now != last and number > 128:
        sys.stdout.buffer.write(f"{chr(number - 1)}\n{chr(number)}\n".encode("utf-8", "ignore"))
    last = now
