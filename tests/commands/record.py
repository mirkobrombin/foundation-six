#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Runs the cases of the userland on Linux and writes one file with every start of a command: what it got, and what
it gave. The program in source/ repeats them on SIX.

    record.py CASES COMMANDS OUTPUT NAME...

CASES is the folder with NAME.cases; NAME can also be a path that ends in .cases, a colon, and the names of the
commands in it with commas. COMMANDS is the folder with the same commands built for Linux. BWRAP names bubblewrap, and SYSTEM the folder of the Linux system whose /usr is used, when they are not the
usual ones."""

import concurrent.futures
import glob
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def lines_of(path):
    found, start, user = [], "", 0
    with open(path, encoding="utf-8") as file:
        for line in file:
            line = line.rstrip("\n")
            if line.startswith("every: "):
                start = line[7:] + "; "
            elif line.startswith("user: "):
                user = int(line[6:])
            # A terminal on Linux is no file or pipe that the program on SIX could repeat.
            elif line.strip() and line[0] != "#" and "import pty" not in line:
                found.append((user, start + line))
    return found


def run(folder, commands, names, number, line):
    """Each line works in the folder /work of a small system of its own, for the user 0 or the one that is named."""
    user, line = line
    place = os.path.join(folder, str(number))
    for part in ("work", "to", "bin"):
        os.makedirs(os.path.join(place, part))
    for name in names:
        shutil.copy(os.path.join(HERE, "recorded.py"), os.path.join(place, "bin", name))
    system = os.environ.get("SYSTEM", "")
    box = [os.environ.get("BWRAP", "bwrap"), "--ro-bind", system + "/usr", "/usr", "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/lib", "/lib"]
    box += ["--symlink", "usr/bin", "/bin", "--dev", "/dev", "--proc", "/proc", "--dir", "/etc", "--tmpfs", "/tmp"]
    for name in ("ld.so.cache", "alternatives"):
        box += ["--ro-bind-try", f"{system}/etc/{name}", f"/etc/{name}"]
    box += ["--perms", "0644", "--file", "9", "/etc/passwd", "--perms", "0644", "--file", "8", "/etc/group"]
    box += ["--bind", os.path.join(place, "work"), "/work", "--bind", os.path.join(place, "to"), "/record/to"]
    box += ["--ro-bind", os.path.join(place, "bin"), "/record/bin", "--ro-bind", commands, "/record/real"]
    box += ["--ro-bind", os.path.join(HERE, "borders.py"), "/record/borders.py"]
    box += ["--unshare-user", "--unshare-pid", "--unshare-net", "--uid", str(user), "--gid", str(user), "--die-with-parent", "--hostname", "six", "--unshare-uts",
            "--cap-add", "ALL"]
    box += ["--clearenv", "--setenv", "PATH", "/record/bin:/usr/bin", "--setenv", "TZ", "Europe/Rome"]
    box += ["--setenv", "LC_ALL", "C", "--setenv", "RECORD_REAL", "/record/real", "--setenv", "RECORD_ROOT", "/work"]
    box += ["--setenv", "RECORD_TO", "/record/to", "--chdir", "/work", "bash", "-c", "umask 022; " + line]
    texts = []
    for wanted, text in ((9, b"root:x:0:0::/:/bin/sh\nada:x:1000:1000::/:/bin/sh\n"), (8, b"root:x:0:\nada:x:1000:\n")):
        reader, writer = os.pipe()
        os.write(writer, text)
        os.close(writer)
        texts.append((reader, wanted))
    shell = "exec " + " ".join(f"{wanted}<&{reader}" for reader, wanted in texts) + '; exec "$@"'
    try:
        # Pipes, since a command that writes to nothing would not be compared.
        done = subprocess.run(["bash", "-c", shell, "box"] + box, stdin=subprocess.DEVNULL, capture_output=True,
                              pass_fds=[reader for reader, _ in texts], timeout=60)
        if done.stderr.startswith(b"bwrap:") or b"syntax error" in done.stderr:
            raise SystemExit(line + "\n" + done.stderr.decode())
    except subprocess.TimeoutExpired:
        print("took too long:", line, file=sys.stderr)
    for reader, _ in texts:
        os.close(reader)
    found = []
    for path in sorted(glob.glob(os.path.join(place, "to", "*.json"))):
        with open(path) as file:
            found.append(json.load(file))
    subprocess.run(["chmod", "-R", "u+rwx", place])
    shutil.rmtree(place, ignore_errors=True)
    return [(line, {**one, "user": user}) for one in found]


def field(value):
    if isinstance(value, int):
        value = str(value)
    if isinstance(value, str):
        value = value.encode()
    return str(len(value)).encode() + b":" + value


def main():
    cases, commands, output, names = sys.argv[1], os.path.abspath(sys.argv[2]), sys.argv[3], sys.argv[4:]
    folder = os.path.abspath(output) + ".work"
    shutil.rmtree(folder, ignore_errors=True)
    lines, all_names = [], []
    for name in names:
        path, _, inside = name.partition(":")
        lines += lines_of(path if inside else os.path.join(cases, name + ".cases"))
        all_names += inside.split(",") if inside else [name]
    names = sorted(set(all_names))
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        turns = [pool.submit(run, folder, commands, names, number, line) for number, line in enumerate(lines)]
        records = [one for turn in turns for one in turn.result()]
    shutil.rmtree(folder, ignore_errors=True)
    unhex = bytes.fromhex
    trees, seen, parts, count = {}, set(), [], 0
    for line, one in records:
        key = json.dumps([one["user"], one["tree"]])
        trees.setdefault(key, []).append((line, one))
    index = []
    for number, (key, group) in enumerate(trees.items()):
        user, tree = json.loads(key)
        parts.append(field("tree") + field(user) + field(len(tree)))
        for path, mode, time, content in tree:
            parts.append(field(unhex(path)) + field(mode) + field(time // 10**9) + field(time % 10**9) + field(unhex(content)))
        for line, one in group:
            same = json.dumps({k: v for k, v in one.items() if k != "tree"}) + key
            if same in seen:
                continue
            seen.add(same)
            count += 1
            index.append({"line": line, **{k: v for k, v in one.items() if k != "tree"}})
            kind, path, place, content = one["input"]
            parts.append(field("case") + field(count) + field(unhex(one["folder"])))
            parts.append(field(kind) + field(unhex(path or "")) + field(place) + field(unhex(content)))
            parts.append(field(one["outputs"][0]) + field(one["outputs"][1]))
            for texts in ([one["name"].encode()] + [unhex(word) for word in one["words"]], one["variables"]):
                parts.append(field(len(texts)) + b"".join(field(text) for text in texts))
            parts.append(field(one["code"]) + field(unhex(one["out"])) + field(unhex(one["errors"])))
            parts.append(field(len(one["changed"])))
            for path, content in one["changed"]:
                parts.append(field(unhex(path)) + field(unhex(content)))
    parts.append(field("end"))
    with open(output, "wb") as file:
        file.write(b"".join(parts))
    with open(output + ".json", "w") as file:
        json.dump(index, file)
    print(f"{count} starts of commands in {len(trees)} folders, {os.path.getsize(output)} bytes")


main()
