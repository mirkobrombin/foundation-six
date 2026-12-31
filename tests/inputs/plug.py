#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Plugs keyboards and mice into a running virtual machine and pulls them out again, some with keys held down, and
compares that with what `hear` says.

    tests/inputs/plug.py BUNDLE DISK SEED COUNT [more arguments for QEMU]

The bundle comes from `system/plug.services`. A device has to be there within some seconds, tell its events, and let go
of everything when it leaves. The machine gives a device up only when the driver did."""
import os
import queue
import random
import subprocess
import sys
import threading
import time

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(root, "tests"))
from machine import Monitor, stop  # noqa: E402

bundle, disk = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
seed, count = int(sys.argv[3]), int(sys.argv[4])
os.chdir(root)
os.makedirs("build/inputs", exist_ok=True)
door = "build/inputs/monitor"
if os.path.exists(door):
    os.remove(door)
place = {} if os.environ.get("FENCE") == "none" else {"iommu_platform": True}
SLOTS = 3
ports = [part for number in range(SLOTS)
         for part in ("-device", f"pcie-root-port,id=slot{number},bus=pcie.0,chassis={number + 1},slot={number + 1}")]
machine = subprocess.Popen(["system/run.sh", bundle, disk, *ports, "-global",
                            "ICH9-LPC.acpi-pci-hotplug-with-bridge-support=off",
                            "-device", "virtio-keyboard-pci" + (",iommu_platform=on" if place else ""),
                            "-qmp", f"unix:{door},server=on,wait=off", *sys.argv[5:]],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
monitor = Monitor(door)
chance = random.Random(seed)
said = queue.SimpleQueue()


def read():
    for line in machine.stdout:
        said.put(line.decode(errors="replace").rstrip())
    said.put(None)


threading.Thread(target=read, daemon=True).start()


def until(test, what, patience=20):
    """The first line that passes a test. Everything else goes out."""
    end = time.monotonic() + patience
    while True:
        try:
            line = said.get(timeout=max(0.001, end - time.monotonic()))
        except queue.Empty:
            line = None
        if line is None:
            print(f"plug: wrong, {what} never came", flush=True)
            stop(machine, monitor)
            sys.exit(1)
        print(line, flush=True)
        if test(line):
            return line


def group(line):
    """The device and the parts of a group."""
    if not line.startswith("hear: group "):
        return None, []
    device, parts = line[12:].split(":", 1)
    numbers = list(map(int, parts.split()))
    return int(device), [tuple(numbers[at:at + 3]) for at in range(0, len(numbers), 3)]


def send(*events):
    answer = monitor.ask("input-send-event", events=list(events))
    if "error" in answer:
        raise RuntimeError(answer["error"]["desc"])


def key(name, isDown):
    return {"type": "key", "data": {"down": isDown, "key": {"type": "qcode", "data": name}}}


def button(name, isDown):
    return {"type": "btn", "data": {"down": isDown, "button": name}}


def plug(slot, kind):
    """The machine refuses the name as long as the last device is there."""
    for _ in range(100):
        answer = monitor.ask("device_add", driver=f"virtio-{kind}-pci", bus=f"slot{slot}", id=f"extra{slot}", **place)
        if "error" not in answer:
            break
        time.sleep(0.1)
    else:
        print("plug: wrong,", answer["error"]["desc"])
        stop(machine, monitor)
        sys.exit(1)
    line = until(lambda line: (254, 0, 0) in group(line)[1], f"a {kind} in slot {slot}")
    return group(line)[0]


def pull(slot, device):
    answer = monitor.ask("device_del", id=f"extra{slot}")
    if "error" in answer:
        raise RuntimeError(answer["error"]["desc"])
    until(lambda line: group(line) == (device, [(253, 0, 0)]), f"the end of device {device}")


def held():
    send(key("f12", True))
    send(key("f12", False))
    return until(lambda line: line.startswith("hear: held"), "what is held")[10:].split()


until(lambda line: line == "hear: ready", "the beginning")
there = {}
done = 0
for turn in range(count):
    slot = chance.randrange(SLOTS)
    if slot in there:
        kind, device = there.pop(slot)
        pull(slot, device)
        # What it held is let go. Everybody else held nothing.
        found = held()
        if found:
            print("plug: wrong, still held", found)
            stop(machine, monitor)
            sys.exit(1)
    else:
        kind = chance.choice(["keyboard", "mouse"])
        device = plug(slot, kind)
        there[slot] = kind, device
        until(lambda line: group(line)[0] == device and (255, 0, 0) in group(line)[1], "its state")
        # The newest device of a kind gets the events.
        if kind == "mouse":
            send({"type": "rel", "data": {"axis": "x", "value": turn + 1}})
            until(lambda line: group(line) == (device, [(2, 0, turn + 1)]), "a move")
            send(button("left", True))
            until(lambda line: group(line) == (device, [(1, 272, 1)]), "a button")
            if chance.random() < 0.5:
                send(button("left", False))
        else:
            send(key("a", True))
            until(lambda line: group(line) == (device, [(1, 30, 1)]), "a key")
            send(key("a", False))
        # Only one device at a time holds something.
        if kind == "mouse":
            pull(slot, there.pop(slot)[1])
            if held():
                print("plug: wrong, a button of a mouse that is gone is still held")
                stop(machine, monitor)
                sys.exit(1)
    done += 1
send(key("f10", True))
send(key("f10", False))
until(lambda line: line == "hear: ok", "the end")
rest = []
while (line := said.get()) is not None:
    rest.append(line)
print("\n".join(rest))
if machine.wait() != 0 or not any("all their memory came back" in line for line in rest):
    print("plug: wrong, the machine did not end well")
    sys.exit(1)
print(f"plug: ok, {done} times")
