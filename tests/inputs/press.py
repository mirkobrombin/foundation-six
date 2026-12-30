#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Presses keys and moves mice and fingers in a virtual machine, and compares that with what `hear` says.

    tests/inputs/press.py BUNDLE DISK SEED COUNT [more arguments for QEMU]

With `system/hear.services` every group of events has to come, in its order and with its values, apart from those that
came while the program slept: after those everything that is held down has to be right. With
`system/frailhear.services` and FRAIL=1 the service fails again and again for COUNT seconds, and only what is held down
at the end counts.
"""
import os
import queue
import random
import subprocess
import sys
import threading
import time

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(root, "tests"))
from machine import Monitor, Window  # noqa: E402

bundle, disk = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
seed, count = int(sys.argv[3]), int(sys.argv[4])
os.chdir(root)
work = "build/inputs"
os.makedirs(work, exist_ok=True)
door, view = work + "/monitor", work + "/view"
for path in door, view:
    if os.path.exists(path):
        os.remove(path)

# The name of a key in QEMU and its number in an event.
KEYS = {"q": 16, "w": 17, "e": 18, "a": 30, "s": 31, "d": 32, "z": 44, "x": 45, "c": 46, "1": 2, "2": 3, "0": 11,
        "shift": 42, "shift_r": 54, "ctrl": 29, "ctrl_r": 97, "alt": 56, "alt_r": 100, "meta_l": 125, "spc": 57,
        "ret": 28, "esc": 1, "tab": 15, "up": 103, "down": 108, "left": 105, "right": 106, "home": 102, "end": 107,
        "delete": 111, "f1": 59, "kp_5": 76, "less": 86}
BUTTONS = {"left": 272, "right": 273, "middle": 274}
MAKES = {"f12": 88, "f11": 87, "f10": 68}


class Player:
    """Presses things by chance, and knows what that has to be on the other side."""

    def __init__(self, monitor):
        self.monitor = monitor
        self.chance = random.Random(seed)
        self.keys, self.buttons, self.places, self.fingers = set(), set(), {}, {}
        self.names = 1
        self.sent = []

    def send(self, events, groups):
        answer = self.monitor.ask("input-send-event", events=events)
        if "error" in answer:
            raise RuntimeError(answer["error"]["desc"])
        self.sent.extend(groups)

    def key(self, name, isDown):
        code = KEYS.get(name) or MAKES[name]
        self.send([{"type": "key", "data": {"down": isDown, "key": {"type": "qcode", "data": name}}}],
                  [("keyboard", ((1, code, int(isDown)),))])
        if name in KEYS:
            (self.keys.add if isDown else self.keys.discard)(name)

    def strike(self, name):
        self.key(name, True)
        self.key(name, False)

    def finger(self, slot, isDown, x, y):
        name = self.names
        events, parts = [], []
        old = self.fingers.get(slot)

        def add(kind, axis, value, number):
            events.append({"type": "mtt", "data": {"type": kind, "slot": slot, "tracking-id": number, "axis": axis,
                                                   "value": value}})

        if not isDown:
            add("end", "x", 0, -1)
            parts += [(3, 47, slot), (3, 57, -1)]
            del self.fingers[slot]
        else:
            if old is None:
                self.names += 1
            else:
                name = old[0]
            add("begin" if old is None else "update", "x", 0, name)
            add("data", "x", x, name)
            add("data", "y", y, name)
            parts += [(3, 47, slot), (3, 57, name), (3, 53, x), (3, 54, y)]
            self.fingers[slot] = (name, x, y)
        self.send(events, [("fingers", tuple(parts))])

    def step(self):
        what = self.chance.randrange(10)
        if what < 5:
            name = self.chance.choice(sorted(KEYS))
            self.key(name, name not in self.keys)
        elif what < 6:
            name = self.chance.choice(sorted(BUTTONS))
            isDown = name not in self.buttons
            self.send([{"type": "btn", "data": {"down": isDown, "button": name}}],
                      [("buttons", ((1, BUTTONS[name], int(isDown)),))])
            (self.buttons.add if isDown else self.buttons.discard)(name)
        elif what < 7:
            x, y = self.chance.randrange(-300, 300), self.chance.randrange(-300, 300)
            self.send([{"type": "rel", "data": {"axis": "x", "value": x}},
                       {"type": "rel", "data": {"axis": "y", "value": y}}], [("mouse", ((2, 0, x), (2, 1, y)))])
        elif what < 8:
            x, y = self.chance.randrange(1, 32768), self.chance.randrange(1, 32768)
            self.send([{"type": "abs", "data": {"axis": "x", "value": x}},
                       {"type": "abs", "data": {"axis": "y", "value": y}}], [("tablet", ((3, 0, x), (3, 1, y)))])
            self.places = {0: x, 1: y}
        else:
            slot = self.chance.randrange(10)
            isDown = slot not in self.fingers or self.chance.randrange(3) != 0
            self.finger(slot, isDown, self.chance.randrange(1, 32768), self.chance.randrange(1, 32768))

    def letGo(self):
        for name in sorted(self.keys):
            self.key(name, False)
        for name in sorted(self.buttons):
            self.send([{"type": "btn", "data": {"down": False, "button": name}}],
                      [("buttons", ((1, BUTTONS[name], 0),))])
        self.buttons = set()
        for slot in sorted(self.fingers):
            self.finger(slot, False, 0, 0)

    def held(self):
        """Everything that is down, as `hear` says it."""
        parts = {(1, KEYS[name], 1) for name in self.keys} | {(1, BUTTONS[name], 1) for name in self.buttons}
        parts |= {(3, code, value) for code, value in self.places.items()}
        for slot, (name, x, y) in self.fingers.items():
            parts |= {(100 + slot, 57, name), (100 + slot, 53, x), (100 + slot, 54, y)}
        return parts


def triples(words):
    numbers = list(map(int, words))
    return [tuple(numbers[at:at + 3]) for at in range(0, len(numbers), 3)]


def kindOf(device, group):
    """Which device it is by what it sends. The buttons can come from each of them."""
    kinds = {part[0] for part in group}
    if kinds == {1}:
        return "buttons" if group[0][1] >= 256 else "keyboard"
    if kinds == {2}:
        return "mouse"
    return "fingers" if group[0][1] >= 47 else "tablet"


place = "" if os.environ.get("FENCE") == "none" else ",iommu_platform=on"
devices = [part for name in ("keyboard", "mouse", "tablet", "multitouch")
           for part in ("-device", f"virtio-{name}-pci{place}")]
machine = subprocess.Popen(["system/run.sh", bundle, disk, *devices, "-device", "virtio-gpu-pci",
                            "-qmp", f"unix:{door},server=on,wait=off", "-vnc", f"unix:{view}", *sys.argv[5:]],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
isFrail = os.environ.get("FRAIL") is not None
monitor = Monitor(door)
window = Window(view)
player = Player(monitor)
problems, heard, anews = [], [], []
isOver = False
starts = good = 0


said = queue.SimpleQueue()


def read():
    """Always reads, or the machine would stand still when nobody takes what it says."""
    for line in machine.stdout:
        said.put(line.decode(errors="replace").rstrip())
    said.put(None)


threading.Thread(target=read, daemon=True).start()


def readUntil(start, patience=None):
    """Reads what the machine says until a line that begins like that, and keeps the groups."""
    global isOver, starts
    end = time.monotonic() + (patience or 1000)
    while True:
        try:
            line = said.get(timeout=max(0.001, end - time.monotonic()))
        except queue.Empty:
            return ""
        if line is None:
            return ""
        if line.startswith("hear: group "):
            device, parts = line[12:].split(":", 1)
            group = triples(parts.split())
            # The state of a device, which every client gets once at first.
            if group[0][0] == 255:
                anews.append(device)
            else:
                heard.append((kindOf(device, group), tuple(group)))
        else:
            print(line, flush=True)
        if line == "hear: begins anew":
            starts += 1
        if line == "hear: ok":
            isOver = True
        if line.startswith(start):
            return line
    return ""


def checkHeld(name, patience=None):
    """Asks what is held down, and compares it."""
    player.strike("f12")
    line = readUntil("hear: held", patience)
    if not line:
        problems.append(f"{name}: no answer")
        return
    found, wanted = set(triples(line[10:].split())), player.held()
    if found != wanted:
        problems.append(f"{name}: too much {sorted(found - wanted)}, missing {sorted(wanted - found)}")


readUntil("hear: ready")
if not isFrail:
    lights = window.lights
    print("press: lights", lights)
    # `hear` wants the patterns 5, 2, 0, 7, 3. Each light changes for itself, first Num Lock, then Caps Lock, then Scroll
    # Lock, which QEMU shows as 2, 4, and 1.
    # With `system/losthear.services` other clients turned them on before and failed, so all have to be off at first.
    # LOST says how many. Each of them turns three lights on, and its end turns them off.
    lost = int(os.environ.get("LOST", "0"))
    if lights[-11:] != [0, 2, 3, 1, 5, 4, 0, 2, 6, 7, 6] or lights.count(7) != lost + 1:
        problems.append(f"the lights were {lights}")
    for _ in range(count):
        player.step()
    checkHeld("after all groups")
    for kind in "keyboard", "buttons", "mouse", "tablet", "fingers":
        found = [group for name, group in heard if name == kind]
        wanted = [group for name, group in player.sent if name == kind]
        if found != wanted:
            at = next((at for at in range(min(len(found), len(wanted))) if found[at] != wanted[at]), None)
            problems.append(f"{kind}: {len(found)} groups and not {len(wanted)}, the first other one is {at}")
        else:
            print(f"press: {kind}, {len(found)} groups, all the same")
    if sorted(anews) != ["0", "1", "2", "3"]:
        problems.append(f"the state came for {anews}")
    player.strike("f11")
    readUntil("hear: rests")
    for _ in range(4000):
        player.step()
    time.sleep(3.5)
    checkHeld("after a rest")
else:
    end = time.monotonic() + count
    while time.monotonic() < end:
        player.step()
        time.sleep(0.002)
    # What was pressed before the last failure is not known to the service that began after it. So everything goes up and
    # down once more, and the answer counts when it did not fail meanwhile.
    for turn in range(20):
        player.letGo()
        for _ in range(100):
            player.step()
        player.places = {0: 1 + turn, 1: 2 + turn}
        player.send([{"type": "abs", "data": {"axis": axis, "value": value}}
                     for axis, value in (("x", 1 + turn), ("y", 2 + turn))], [])
        before = len(problems)
        begun = starts
        checkHeld(f"turn {turn}", 2)
        if len(problems) != before:
            # Only a failure of the service is an excuse, and that ends with a new beginning.
            if starts != begun or readUntil("hear: begins anew", 12):
                problems.pop()
            continue
        good += 1
        time.sleep(0.3)
    print(f"press: {starts} new beginnings, {good} times everything held was right")
    if starts < 3 or good < 3:
        problems.append("too few to prove something")
while not isOver and machine.poll() is None:
    player.strike("f10")
    readUntil("hear: ok", 1)
readUntil("no program is left", 10)
machine.wait()
for problem in problems:
    print("press: PROBLEM", problem[:600])
print(f"press: {len(player.sent)} groups sent, {len(problems)} problems")
sys.exit(0 if isOver and not problems else 1)
