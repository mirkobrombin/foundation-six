#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Lists which PCI drivers of a running Linux the Linux of the container can be built with.

  matrix.py MODULES SOURCE CONFIG

MODULES is a folder such as /usr/lib/modules/7.3.11, which is only read. SOURCE is the unpacked Linux, and CONFIG the
result of `make ARCH=um allmodconfig` there, with CONFIG_COMPILE_TEST off and the lines of container/config. A driver
that can be chosen has not been tried with a device yet: docs/drivers.md says which ones were.
"""
import collections
import pathlib
import re
import sys


def name_of(path):
    return re.sub(r"\.ko(\..*)?$", "", pathlib.Path(path).name).replace("-", "_")


def drivers(modules):
    """The folder and the name of every driver, with the kinds of devices that it names."""
    kinds = collections.defaultdict(set)
    for line in (modules / "modules.alias").read_text().splitlines():
        if line.startswith("alias "):
            alias, module = line.split(None, 2)[1:]
            kinds[module].add(alias.split(":")[0])
    for entry in (modules / "modules.builtin.modinfo").read_bytes().split(b"\0"):
        found = re.match(rb"([\w-]+)\.alias=(.*)", entry)
        if found:
            kinds[found[1].decode()].add(found[2].decode().split(":")[0])
    paths = [str(path.relative_to(modules)) for path in modules.rglob("*.ko*")]
    for path in sorted(paths + (modules / "modules.builtin").read_text().split()):
        folder = re.sub(r"^(kernel|extra|updates)/", "", str(pathlib.Path(path).parent))
        yield folder, name_of(path), kinds[name_of(path)]


def settings(source):
    """Which setting builds a driver, from the Makefiles."""
    found = {}
    for top in ("drivers", "sound"):
        for makefile in [*(source / top).glob("**/Makefile"), *(source / top).glob("**/Kbuild")]:
            text = makefile.read_text(errors="replace").replace("\\\n", " ")
            for line in re.finditer(r"^\s*obj-\$\((CONFIG_\w+)\)\s*[+:]?=\s*(.*)$", text, re.M):
                for part in line[2].split():
                    if part.endswith(".o"):
                        found.setdefault((str(makefile.parent.relative_to(source)), name_of(part[:-2])), line[1])
    return found


def main():
    modules, source, config = map(pathlib.Path, sys.argv[1:4])
    chosen = set(re.findall(r"^(CONFIG_\w+)=[ym]$", config.read_text(), re.M))
    known = settings(source)
    groups = collections.defaultdict(lambda: ([], []))
    for folder, name, kinds in drivers(modules):
        if "pci" in kinds and folder.startswith(("drivers/", "sound/")):
            group = "/".join(folder.split("/")[:3])
            groups[group][0 if known.get((folder, name)) in chosen else 1].append(name)
    for group, (yes, no) in sorted(groups.items()):
        print(f"{group}: {len(yes)} of {len(yes) + len(no)}")
        for word, names in (("can", yes), ("cannot", no)):
            if names:
                print(f"  {word}: {' '.join(sorted(names))}")
    print(f"all: {sum(len(yes) for yes, _ in groups.values())} of {sum(len(a) + len(b) for a, b in groups.values())}")


main()
