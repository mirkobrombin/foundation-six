# SPDX-License-Identifier: MPL-2.0
"""A virtual machine as its tests see it from outside: its monitor, and a window that shows its screen."""
import json
import socket
import struct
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
        # Whole pictures, screens that change their size, and the lights of the keyboard.
        self.socket.sendall(struct.pack(">BxHiii", 2, 3, 0, -308, -261))
        self.socket.sendall(struct.pack(">BBHHHH", 3, 0, 0, 0, 1, 1))
        self.lights = []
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
                    _, _, width, height, form = struct.unpack(">HHHHi", self.take(12))
                    if form == 0:
                        self.take(width * height * 4)
                    elif form == -308:
                        self.take(16 * self.take(4)[0])
                    elif form == -261:
                        self.lights.append(self.take(1)[0])
                self.socket.sendall(struct.pack(">BBHHHH", 3, 1, 0, 0, 1, 1))
        except (EOFError, OSError):
            pass

    def resize(self, width, height):
        self.socket.sendall(struct.pack(">BxHHBxIHHHHI", 251, width, height, 1, 0, 0, 0, width, height, 0))
