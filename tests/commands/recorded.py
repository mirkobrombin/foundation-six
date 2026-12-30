#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Stands in for a command while a line of the cases runs on Linux, and writes down what the command got and gave.

It runs the command itself with the same words, and passes everything on. RECORD_REAL is the folder with the
commands, RECORD_ROOT the folder in which the line works, and RECORD_TO the folder for the records."""

import ctypes
import hashlib
import json
import os
import stat
import subprocess
import sys
import threading
import uuid

MOST = 1 << 20
PR_CAP_AMBIENT, PR_CAP_AMBIENT_CLEAR_ALL = 47, 4
OWN = {"PATH", "PWD", "OLDPWD", "SHLVL", "_", "HOME", "LC_CTYPE_KEPT"}


def snapshot(root):
    """The folder and everything in it: path, rights with the kind, time, content or target. None if it is too large."""
    found, size = [], 0
    for folder, folders, files in os.walk(root):
        folders.sort()
        for name in ([b""] if folder == root else []) + sorted(folders + files):
            path = os.path.join(folder, name) if name else root
            facts = os.lstat(path)
            kind, content = stat.S_IFMT(facts.st_mode), b""
            if kind == stat.S_IFREG:
                size += facts.st_size
                if size > MOST or facts.st_nlink > 1:
                    return None
                with open(path, "rb") as file:
                    content = file.read()
            elif kind == stat.S_IFLNK:
                content = os.readlink(path)
            elif kind not in (stat.S_IFDIR, stat.S_IFIFO):
                return None
            shown = os.path.relpath(path, root) if name else b"."
            found.append([shown.hex(), facts.st_mode, facts.st_mtime_ns, content.hex()])
    return found


def place_of(number):
    """What an open file is: closed, null, full, a path in the folder with a position, or something else."""
    try:
        facts = os.fstat(number)
    except OSError:
        return "closed", None, 0
    path = os.fsencode(os.readlink(f"/proc/self/fd/{number}"))
    if path in (b"/dev/null", b"/dev/full"):
        return path[5:].decode(), None, 0
    root = os.fsencode(os.environ["RECORD_ROOT"])
    if number == 0 and stat.S_ISREG(facts.st_mode) and path.startswith(root + b"/") and os.path.exists(path):
        return "file", os.path.relpath(path, root).hex(), os.lseek(0, 0, os.SEEK_CUR)
    return "other", None, 0


def main():
    name = os.path.basename(sys.argv[0])
    places = [place_of(number) for number in range(3)]
    words = [os.fsencode(word) for word in sys.argv[1:]]
    real = os.path.join(os.environ["RECORD_REAL"], name)
    given = {key: value for key, value in os.environ.items() if not key.startswith("RECORD_")}
    root = os.fsencode(os.environ["RECORD_ROOT"])
    before = snapshot(root)
    kind, content = places[0][0], b""
    if kind == "other":
        while len(content) <= MOST:
            piece = os.read(0, MOST + 1 - len(content))
            if not piece:
                break
            content += piece
    is_kept = before is not None and len(content) <= MOST and all(place[0] != "closed" for place in places[1:])
    names = {number: open(os.path.join(os.environ["RECORD_TO"], f"{uuid.uuid4()}.part"), "wb+") for number in (1, 2)}

    def prepare():
        os.umask(0o022)
        if os.getuid() != 0:
            # This program has to read every file, but the command only what its user may.
            ctypes.CDLL(None).prctl(PR_CAP_AMBIENT, PR_CAP_AMBIENT_CLEAR_ALL, 0, 0, 0)
        if kind == "closed":
            os.close(0)

    outputs = {}
    for number in (1, 2):
        outputs[number] = names[number] if is_kept and places[number][0] == "other" else number
    running = subprocess.Popen(
        [name.encode()] + words,
        executable=real,
        env=given,
        stdin=subprocess.PIPE if kind == "other" else None,
        stdout=outputs[1] if places[1][0] != "closed" else None,
        stderr=outputs[2] if places[2][0] != "closed" else None,
        preexec_fn=prepare,
    )

    def feed():
        try:
            running.stdin.write(content)
            while len(content) > MOST:
                piece = os.read(0, 65536)
                if not piece:
                    break
                running.stdin.write(piece)
        except OSError:
            pass
        try:
            running.stdin.close()
        except OSError:
            pass

    if kind == "other":
        threading.Thread(target=feed, daemon=True).start()
    code = running.wait()
    code = 128 - code if code < 0 else code
    gave = {}
    for number in (1, 2):
        names[number].seek(0)
        gave[number] = names[number].read()
        os.unlink(names[number].name)
    after = snapshot(root) if is_kept else None
    if is_kept and after is not None and max(map(len, gave.values())) <= MOST:
        old = {entry[0]: entry for entry in before}
        new = {entry[0]: entry for entry in after}
        # A command may write a file. Whoever takes one away or makes something else is left out here.
        changed = [entry for key, entry in new.items() if old.get(key, [0] * 4)[3] != entry[3] or key not in old]
        if set(old) <= set(new) and all(stat.S_ISREG(entry[1]) for entry in changed):
            record = {
                "name": name,
                "words": [word.hex() for word in words],
                "variables": [f"{key}={value}" for key, value in given.items() if key not in OWN],
                "folder": os.path.relpath(os.getcwdb(), root).hex(),
                "tree": before,
                "input": [kind, places[0][1], places[0][2], content.hex()],
                "outputs": [places[1][0], places[2][0]],
                "code": code,
                "out": gave[1].hex(),
                "errors": gave[2].hex(),
                "changed": [[entry[0], entry[3]] for entry in changed],
            }
            text = json.dumps(record, sort_keys=True).encode()
            with open(os.path.join(os.environ["RECORD_TO"], hashlib.sha256(text).hexdigest() + ".json"), "wb") as file:
                file.write(text)
    for number in (1, 2):
        if gave[number]:
            try:
                view = memoryview(gave[number])
                while view:
                    view = view[os.write(number, view):]
            except OSError:
                pass
    os._exit(code)


main()
