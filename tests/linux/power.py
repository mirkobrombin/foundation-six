#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
# Takes the power away from a disk at some moments, for power.sh.
#   power.py cut IMAGE LOG OUT SEED NUMBER   makes the disk OUT.NUMBER as it could be after a moment of the log
#   power.py judge LOG SAID SEED NUMBER SHOWN  whether what a program finds there is right
# The log is what QEMU's blklogwrites writes: every write and every flush in their order. A write that no flush
# followed may be there or not. With LOSE=1 in the environment one write in four is lost although a flush followed: a
# disk like that has to be found wrong.
import os
import random
import re
import struct
import sys

MAGIC, FLUSH, FUA, DISCARD = 0x6A736677736872, 1, 2, 4
MARK = re.compile(rb"POWERMARK (begin|kept) (\d{6}) (.) (\d+)\.")


def entries(path):
    log = open(path, "rb")
    magic, _, _, size = struct.unpack("<QQQI", log.read(28))
    assert magic == MAGIC, "no log"
    log.seek(size)
    while True:
        head = log.read(size)
        if len(head) < 32:
            return
        sector, count, flags, _ = struct.unpack("<QQQQ", head[:32])
        data = b"" if flags & DISCARD else log.read(count * size)
        if len(data) < count * size and not flags & DISCARD:
            return
        yield sector * size, flags, data


def marks(path):
    """The place in the log where each step began, and where it was over."""
    found = {"begin": {}, "kept": {}}
    steps = {}
    for place, (_, _, data) in enumerate(entries(path)):
        if b"POWERMARK" not in data:
            continue
        for what, step, kind, slot in MARK.findall(data):
            found[what.decode()].setdefault(int(step), place)
            steps[int(step)] = (kind.decode(), int(slot))
    return found, steps


def moment(log, seed, number):
    """Half of the moments are right after a step was over, the others where much was on its way to the disk."""
    chance = random.Random(seed * 1000 + number)
    found, _ = marks(log)
    first = found["begin"][min(found["begin"])]
    if number % 2:
        return chance, found["kept"][chance.choice(sorted(found["kept"]))]
    loose, count = [], 0
    for _, flags, data in entries(log):
        count = 0 if flags & FLUSH else count + 1
        loose.append(count)
    return chance, max((chance.randrange(first, len(loose)) for _ in range(6)), key=lambda place: loose[place])


def cut(image, log, out, seed, number):
    chance, end = moment(log, seed, number)
    kept, loose = [], []
    for place, (at, flags, data) in enumerate(entries(log)):
        if place > end:
            break
        if flags & FLUSH:
            kept += loose
            loose = []
        if data:
            (kept if flags & FUA else loose).append((at, data))
    # Any of the last ones can be lost, in whole sectors.
    likely = chance.choice((0, 0.2, 0.5, 0.9))
    last = 0
    disk = open(f"{out}.{number}", "wb")
    disk.write(open(image, "rb").read())
    for at, data in kept:
        disk.seek(at)
        disk.write(data)
    for at, data in loose:
        if chance.random() < likely:
            size = len(data) if chance.random() < 0.8 else chance.randrange(0, len(data) // 512 + 1) * 512
            disk.seek(at)
            disk.write(data[:size])
            last += 1
    disk.close()
    if os.environ.get("LOSE"):
        # The same again, as a disk that says too early that something is safe.
        with open(f"{out}.{number}", "r+b") as disk:
            begins = open(image, "rb")
            for at, data in kept[-200:]:
                if chance.random() < 0.25:
                    begins.seek(at)
                    disk.seek(at)
                    disk.write(begins.read(len(data)))
    print(f"moment {number}: {end} writes, {last} of the last {len(loose)} are there")


def judge(log, said, seed, number, shown):
    _, end = moment(log, seed, number)
    found, steps = marks(log)
    into = {int(a): int(b) for a, b in re.findall(r"power: into (\d+) (\d+)", open(said).read())}
    counts = {int(a): int(b) for a, b in re.findall(r"power: records (\d+) (\d+)", open(said).read())}
    begun = {step for step, place in found["begin"].items() if place <= end}
    over = {step for step, place in found["kept"].items() if place <= end}
    text = open(shown).read()
    wrong = []
    if "power: all said" not in text:
        wrong.append("the program did not come to its end")
    synced = max([step for step in over if steps[step][0] == "w"], default=0)
    whole = {}
    for kind, slot, step, how in re.findall(r"power: whole (.) (\d+) (\d+) (good|bad)", text):
        whole[kind, int(slot)] = (int(step), how == "good")
    for kind in "rsn":
        for slot in range(3):
            mine = [step for step in sorted(begun) if steps[step] == (kind, slot)]
            # What nobody waited for is only there once everything was kept.
            sure = max([step for step in mine if step in over and (kind != "n" or step < synced)], default=0)
            step, good = whole.get((kind, slot), (0, False))
            newer = [each for each in mine if each > sure]
            if kind == "r":
                right = (step in mine and good and step >= sure) or (not sure and (kind, slot) not in whole)
            else:
                # It is written in place, so the newest one can be there in part.
                right = bool(newer) or (step == sure and good) or not sure
            if not right:
                wrong.append(f"{kind}{slot} has step {step} ({good}), and {sure} was kept")
    made = {steps[step][1]: step for step in begun if steps[step][0] == "c"}
    removed = {steps[step][1]: step for step in begun if steps[step][0] == "d"}
    for slot, step in made.items():
        there = ("c", slot) in whole
        if step in over and slot not in removed and whole.get(("c", slot)) != (step, True):
            wrong.append(f"c{slot} was kept and is {whole.get(('c', slot))}")
        if slot in removed and removed[slot] in over and there:
            wrong.append(f"c{slot} was removed and is there")
    for kind, slot in whole:
        if kind == "c" and slot not in made:
            wrong.append(f"c{slot} comes from later")
    cells = 0
    for kind, slot, cell, least, most, how in re.findall(r"power: cell (.) (\d+) (\d+) (\d+) (\d+) (good|bad)", text):
        cells += 1
        mine = [step for step in begun if steps[step] == (kind, int(slot)) and into.get(step, int(cell)) == int(cell)]
        sure = max([step for step in mine if step in over], default=0)
        allowed = {0, *mine}
        if how != "good" or int(least) < sure or int(least) not in allowed or int(most) not in allowed:
            wrong.append(f"cell {cell} of {kind}{slot} has {least} to {most} ({how}), and {sure} was kept")
    if cells != 240:
        wrong.append(f"{cells} cells are there")
    for slot, count in re.findall(r"power: records a (\d+) (\d+)", text):
        sure = max([counts[step] for step in over if steps[step] == ("a", int(slot))], default=0)
        if int(count) < sure:
            wrong.append(f"a{slot} has {count} records, and {sure} were kept")
    for one in wrong[:12]:
        print(f"moment {number}: WRONG, {one}")
    if not wrong:
        print(f"moment {number}: right, {len(over)} steps were kept")
    return bool(wrong)


if sys.argv[1] == "cut":
    cut(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6]))
else:
    sys.exit(judge(sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]))
