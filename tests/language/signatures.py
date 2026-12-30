#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Compares how the library of the language declares its C functions with how the runtime defines them. The linker sees
only names, so a wrong order of the parameters would be found by a program that reads a strange address.

    signatures.py LIBRARY RUNTIME"""

import pathlib
import re
import sys

FUNCTION = re.compile(r"(@callback\([^()]*\)\s*)?extern\s+c\s+fn\s+\w+\s*\((.*?)\)\s*([\w<>*.\s]*?)\s+as\s+(\w+)(\s*\{)?", re.S)
SIZES = {
    "u64": "64", "usize": "64", "i64": "64", "isize": "64", "u32": "32", "i32": "32", "u16": "16", "i16": "16",
    "u8": "8", "i8": "8", "bool": "bit", "f64": "double", "f32": "float", "void": "nothing", "never": "nothing",
}


def kind(text):
    text = " ".join(text.split())
    if text.startswith(("*", "extern", "fn")) or text == "String" or text[:1] == "[":
        return "address"
    return SIZES.get(text, text)


def given(text):
    return "text" if text.strip() in ("String", "bare.TextValue") else kind(text)


def parameters(text):
    text = re.sub(r"//.*", "", text)
    parts, depth, part = [], 0, ""
    for letter in text:
        depth += letter in "([<"
        depth -= letter in ")]>"
        if letter == "," and depth == 0:
            parts.append(part)
            part = ""
        else:
            part += letter
    parts.append(part)
    found = []
    for part in filter(None, (part.strip() for part in parts)):
        name, _, kept = part.partition(" ")
        found.append("address" if name.startswith("&") else kind(kept))
    return found


def functions(folder, defined):
    found = {}
    for path in sorted(pathlib.Path(folder).rglob("*.fn")):
        source = path.read_text()
        # A function as a parameter has parentheses of its own.
        source = re.sub(r"extern c fn\([^()]*\)\s*\*?\w+", "*void", source)
        for match in FUNCTION.finditer(source):
            if bool(match[5]) == defined:
                takes, gives = parameters(match[2]), "gives " + given(match[3])
                if match[1]:
                    # The compiler adds the operation, and the result comes when the operation is finished.
                    takes, gives = [*takes, "address"], "gives nothing"
                found.setdefault(match[4], set()).add((*takes, gives))
    return found


def main():
    declared, made = functions(sys.argv[1], False), functions(sys.argv[2], True)
    both, wrong = sorted(declared.keys() & made.keys()), 0
    for name in both:
        for one in declared[name] - made[name]:
            wrong += 1
            print(f"{name}: declared {', '.join(one)}; defined {', '.join(sorted(made[name])[0])}")
    print(f"{len(both)} functions are in both, {wrong} declared in another way")
    sys.exit(1 if wrong or not both else 0)


main()
