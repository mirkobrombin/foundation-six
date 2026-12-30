# SPDX-License-Identifier: MPL-2.0
"""A virtual machine as its tests see it from outside: its monitor, a window that shows its screen, and one with a desktop."""
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time


class Monitor:
    """The machine from outside (QMP)."""

    def __init__(self, path):
        self.socket = socket.socket(socket.AF_UNIX)
        for _ in range(200):
            try:
                self.socket.connect(path)
                break
            except OSError:
                time.sleep(0.02)
        self.text = self.socket.makefile("rw")
        json.loads(self.text.readline())
        self.ask("qmp_capabilities")

    def ask(self, what, **arguments):
        self.text.write(json.dumps({"execute": what, "arguments": arguments}) + "\n")
        self.text.flush()
        while True:
            answer = json.loads(self.text.readline())
            if "return" in answer or "error" in answer:
                return answer


class Window:
    """A window that shows the first screen, over the protocol of remote screens (RFC 6143)."""

    def __init__(self, path):
        self.socket = socket.socket(socket.AF_UNIX)
        self.socket.connect(path)
        self.take(12)
        self.socket.sendall(b"RFB 003.008\n")
        self.take(self.take(1)[0])
        # Nobody has to say who they are.
        self.socket.sendall(b"\x01")
        self.take(4)
        self.socket.sendall(b"\x01")
        head = self.take(24)
        self.take(struct.unpack(">I", head[20:])[0])
        # Whole pictures, screens that change their size, the lights of the keyboard, and the pointer.
        self.socket.sendall(struct.pack(">BxHiiii", 2, 4, 0, -308, -261, -239))
        self.socket.sendall(struct.pack(">BBHHHH", 3, 0, 0, 0, 1, 1))
        self.lights = []
        self.pointers = []
        threading.Thread(target=self.read, daemon=True).start()

    def take(self, size):
        text = b""
        while len(text) < size:
            part = self.socket.recv(size - len(text))
            if not part:
                raise EOFError("the window is closed")
            text += part
        return text

    def read(self):
        """Reads whatever comes, and keeps the lights in the order in which they came."""
        try:
            while True:
                kind = self.take(1)[0]
                if kind == 3:
                    self.take(struct.unpack(">3xI", self.take(7))[0])
                    continue
                if kind != 0:
                    continue
                for _ in range(struct.unpack(">xH", self.take(3))[0]):
                    x, y, width, height, form = struct.unpack(">HHHHi", self.take(12))
                    if form == 0:
                        self.take(width * height * 4)
                    elif form == -308:
                        self.take(16 * self.take(4)[0])
                    elif form == -261:
                        self.lights.append(self.take(1)[0])
                    elif form == -239:
                        # The point that it shows at, the size, four bytes for each pixel, and which ones are seen.
                        self.pointers.append((x, y, width, height, self.take(width * height * 4),
                                              self.take((width + 7) // 8 * height)))
                self.socket.sendall(struct.pack(">BBHHHH", 3, 1, 0, 0, 1, 1))
        except (EOFError, OSError):
            pass

    def resize(self, width, height):
        self.socket.sendall(struct.pack(">BxHHBxIHHHHI", 251, width, height, 1, 0, 0, 0, width, height, 0))


class Screen:
    """SIX in a virtual machine with a screen of 1280 to 800 points, a keyboard, and a tablet, until its desktop begins."""

    width, height = 1280, 800
    # The keys that need another one, on a keyboard of the USA, and those with a name of their own.
    shifted = {"(": "9", ")": "0", "!": "1", "+": "equal"}
    names = {" ": "spc", ",": "comma", ".": "dot"}

    def __init__(self, bundle, disk, folder, more=()):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.folder, self.said = folder, []
        door, view = os.path.join(folder, "monitor"), os.path.join(folder, "view")
        for path in door, view:
            if os.path.exists(path):
                os.remove(path)
        place = "" if os.environ.get("FENCE") == "none" else ",iommu_platform=on"
        self.machine = subprocess.Popen(
            [os.path.join(root, "system/run.sh"), bundle, disk, "-device", f"virtio-gpu-pci,id=card{place}",
             "-device", f"virtio-keyboard-pci{place}", "-device", f"virtio-tablet-pci{place}",
             "-vnc", f"unix:{view},display=card", "-qmp", f"unix:{door},server=on,wait=off", *more],
            env={**os.environ, "READONLY": "off"}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.until("compositor: begins")
        self.monitor = Monitor(door)

    def until(self, word):
        """The next line that begins with a word. Several programs speak at once, so the other lines stay for later."""
        for at, line in enumerate(self.said):
            if line.startswith(word):
                return self.said.pop(at)
        for line in self.machine.stdout:
            line = line.decode(errors="replace").rstrip()
            print(line, flush=True)
            if line.startswith(word):
                return line
            self.said.append(line)
        sys.exit(f"the machine ended before `{word}`")

    def send(self, *events):
        said = self.monitor.ask("input-send-event", events=list(events))
        if "error" in said:
            sys.exit(said["error"]["desc"])
        time.sleep(0.015)

    def press(self, *codes):
        """Presses keys one after the other, and lets them go."""
        for down, order in (True, codes), (False, reversed(codes)):
            for code in order:
                self.send({"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": code}}})

    def type(self, text):
        for letter in text:
            plain = self.shifted.get(letter, letter.lower())
            held = ["shift"] if letter in self.shifted or letter.isupper() else []
            self.press(*held, self.names.get(plain, plain))

    def move(self, x, y):
        """Puts the pointer on a point. The tablet has 32768 places in each direction."""
        self.send(*({"type": "abs", "data": {"axis": axis, "value": (2 * at + 1) * 32768 // (2 * size)}}
                    for axis, at, size in (("x", x, self.width), ("y", y, self.height))))

    def button(self, down):
        self.send({"type": "btn", "data": {"down": down, "button": "left"}})

    def click(self):
        self.button(True)
        self.button(False)

    def shoot(self):
        """The points of the screen as red, green, and blue, or nothing while there is none."""
        path = os.path.join(self.folder, "now.ppm")
        if "error" in self.monitor.ask("screendump", filename=path, device="card"):
            return None
        with open(path, "rb") as file:
            kind, size, depth, points = file.read().split(b"\n", 3)
        return points if size == b"%d %d" % (self.width, self.height) else None

    def end(self):
        """What the machine still says until it ends."""
        text = self.machine.stdout.read().decode(errors="replace").replace("\r", "")
        self.machine.wait()
        return "\n".join(self.said) + text
