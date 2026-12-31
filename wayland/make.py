#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Writes wayland/source/protocol.fn from the XML files of the protocols.

    wayland/make.py FOLDER

Each interface gets a number, each request and event its number within the interface, and each request a shape: what
its parts are, four bits for each from the lowest on, and from bit 56 on the version that brought it.
"""
import os
import re
import sys
import xml.etree.ElementTree as tree

files = ["wayland", "xdg-shell", "viewporter", "fractional-scale-v1", "cursor-shape-v1",
         "xdg-decoration-unstable-v1", "wlr-layer-shell-unstable-v1", "xdg-output-unstable-v1",
         "wlr-foreign-toplevel-management-unstable-v1", "singularity-preview-unstable-v1",
         "xdg-activation-v1", "single-pixel-buffer-v1", "presentation-time", "primary-selection-unstable-v1",
         "idle-inhibit-unstable-v1", "ext-idle-notify-v1", "keyboard-shortcuts-inhibit-unstable-v1",
         "xdg-foreign-unstable-v2", "wlr-screencopy-unstable-v1", "ext-session-lock-v1", "text-input-unstable-v3",
         "input-method-unstable-v2", "virtual-keyboard-unstable-v1", "ext-foreign-toplevel-list-v1",
         "ext-image-capture-source-v1", "ext-image-copy-capture-v1"]
kinds = {"uint": 1, "int": 2, "fixed": 3, "string": 4, "object": 5, "new_id": 6, "array": 7, "fd": 8}
maybe = {"string": 9, "object": 10}
# Without a named interface a new object comes with its interface and its version.
known = 1 << 52


def camel(name):
    return "".join(part[:1].upper() + part[1:] for part in name.split("_"))


def title(name):
    name = re.sub(r"_v\d+$", "", name)
    return camel(name[3:] if name.startswith("wl_") else name[1:] if name.startswith("z") else name)


def shape(request):
    parts = []
    for part in request.findall("arg"):
        kind = part.get("type")
        if kind == "new_id" and not part.get("interface"):
            parts += [4, 1]
        parts.append(maybe[kind] if part.get("allow-null") and kind in maybe else kinds[kind])
    assert len(parts) <= 12
    return sum(one << 4 * at for at, one in enumerate(parts)) | known | int(request.get("since", 1)) << 56


found = []
for file in files:
    for one in tree.parse(os.path.join(sys.argv[1], file + ".xml")).getroot().iter("interface"):
        # The first shell of the protocol, which nobody uses any more.
        if not one.get("name").startswith("wl_shell"):
            found.append(one)
lines = ["// SPDX-License-Identifier: MPL-2.0", "package six.wayland", "",
         "// Written by wayland/make.py from the files of the protocols.", ""]
# A request can have the name of another interface.
taken = {title(one.get("name")) for one in found}
shapes = []
names = []
versions = []
for number, one in enumerate(found, 1):
    name = title(one.get("name"))
    lines += [f"/// {one.get('name')}.", f"const {name} usize = {number}"]
    names.append(f'        {number}: "{one.get("name")}"')
    versions.append(f"        {number}: {one.get('version')}")
    for at, request in enumerate(one.findall("request")):
        called = name + camel(request.get("name"))
        lines.append(f"const {called}{'Request' if called in taken else ''} usize = {at}")
        shapes.append(f"        {number * 64 + at}: {shape(request)}")
    for at, event in enumerate(one.findall("event")):
        lines.append(f"const On{name}{camel(event.get('name'))} usize = {at}")
    lines.append("")
lines += ["/// The name of an interface.", "fn NameOf(kind usize) String {", "    match kind {", *names,
          '        _: ""', "    }", "}", "",
          "/// The highest version of an interface in these files.", "fn VersionOf(kind usize) u32 {",
          "    match kind {", *versions, "        _: 0", "    }", "}", "",
          "/// The shape of a request, or 0 when there is none with this number.",
          "fn ShapeOf(kind usize, code usize) u64 {", "    if code > 63 return 0",
          "    match kind * 64 + code {", *shapes, "        _: 0", "    }", "}", ""]
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "source", "protocol.fn"), "w") as out:
    out.write("\n".join(lines))
