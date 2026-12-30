#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Writes numbers with a point and their texts, for the test of the runtime. Each line has the bits of the number,
the kind of text, how many digits it has, and the text that C
gives, but with the longer word for a number without end."""

import random
import struct

random.seed(20)


def bits(value):
    return struct.unpack("<Q", struct.pack("<d", value))[0]


def line(value, kind, digits):
    text = f"%.{digits}{'f' if kind == 0 else 'g'}" % value
    text = text.replace("inf", "Infinity")
    print(bits(value), kind, digits, text)


special = [0.0, -0.0, 0.5, 1.5, 2.5, 0.125, 1.0, 9.5, 99.95, 999999.5, 1e21, 1e22, 1e23, 5e-324, 2.2250738585072014e-308,
           1.7976931348623157e308, float("inf"), float("-inf"), 0.1, 1 / 3, 123456789012345680.0]
for value in special:
    for digits in (0, 1, 2, 3, 6, 17, 30):
        line(value, 0, digits)
        # The runtime gives 17 digits at most in this form.
        line(value, 1, min(digits, 17))
for _ in range(4000):
    value = struct.unpack("<d", struct.pack("<Q", random.getrandbits(64)))[0]
    if value != value:
        continue
    line(value, random.randrange(2), random.randrange(18))
for _ in range(4000):
    value = random.choice([1, -1]) * round(random.uniform(0, 10 ** random.randrange(1, 12)), random.randrange(8))
    line(value, random.randrange(2), random.randrange(18))
