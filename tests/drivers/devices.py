#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Tests a driver of Linux in a container with a disk of a virtual machine, after build.sh and container/build.sh.

  disk.py LINUX [DEVICE] [MEGABYTES]

LINUX is the program that container/build.sh made. DEVICE is virtio (with our own driver as well) or nvme. Each round
starts a machine, and the bytes in the file of its disk are compared with what the system read and wrote:
  read   a disk with random bytes, whose sum has to be the same inside and outside, also with our own driver
  write  the system fills the disk, and the file has to have every byte
  renew  the same, while containers are ended again and again
"""
import hashlib
import os
import pathlib
import re
import subprocess
import sys

import numpy

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
WORK = ROOT / "build" / "drivers"
PAGE = 4096
DEVICES = {
    "virtio": "virtio-blk-pci,drive=disk,iommu_platform=on,disable-legacy=on",
    "nvme": "nvme,drive=disk,serial=six",
}


def total(numbers):
    """The sum that the program bulk tells: each page has a hash of its place and its numbers."""
    hashes = numpy.arange(len(numbers), dtype=numpy.uint64)
    for column in range(numbers.shape[1]):
        hashes = (hashes ^ numbers[:, column]) * numpy.uint64(1099511628211)
    return int(numpy.add.reduce(hashes))


def wanted(pages):
    """What the program bulk writes."""
    mixed = numpy.arange(1, pages * PAGE // 8 + 1, dtype=numpy.uint64) * numpy.uint64(0x9E3779B97F4A7C15)
    return (mixed ^ mixed >> numpy.uint64(29)).reshape(pages, PAGE // 8)


def numbers_of(disk):
    return numpy.fromfile(disk, dtype=numpy.uint64).reshape(-1, PAGE // 8)


def pack(folder, output):
    names = "\n".join(sorted(os.listdir(folder))) + "\n"
    with open(output, "wb") as file:
        subprocess.run(["cpio", "-o", "-H", "newc", "--quiet"], cwd=folder, input=names.encode(), stdout=file, check=True)


def make_box(linux):
    """The archive for the container: the personality, no files, and the words that Linux starts with."""
    folder = WORK / "box.files"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "personality").write_bytes((ROOT / "build/bundle/personality").read_bytes())
    root = WORK / "root.files"
    (root / "tmp").mkdir(parents=True, exist_ok=True)
    (root / "dev").mkdir(exist_ok=True)
    (root / "linux").write_bytes(pathlib.Path(linux).read_bytes())
    (root / "linux").chmod(0o755)
    pack(root, folder / "root.cpio")
    words = ["/linux", "seccomp=on", "mem=64M", "vfio_uml.device=0000:00:01.0", "panic=-1", "quiet", "loglevel=5"]
    (folder / "start").write_text("\n".join(words) + "\n")
    pack(folder, WORK / "box")


def run(name, what, disk, device):
    services = WORK / "services"
    services.write_text((HERE / f"{name}.services").read_text().replace("WHAT", str(what)))
    bundle = WORK / "bundle.cpio"
    files = [str(WORK / "box")] if name == "linux" else []
    subprocess.run([str(ROOT / "system/make.sh"), str(bundle), str(ROOT / "build/keys"), str(services), *files], check=True)
    machine = subprocess.run(
        [str(ROOT / "run.sh"), "-drive", f"file={disk},if=none,id=disk,format=raw,cache=unsafe", "-device", DEVICES[device]],
        env={**os.environ, "BUNDLE": str(bundle), "MEMORY": "512", "LIMIT": os.environ.get("LIMIT", "200")},
        stdout=subprocess.PIPE, text=True, errors="replace")
    said = dict(re.findall(r"bulk: (\w+) (\d+)", machine.stdout))
    (WORK / "output").write_text(machine.stdout)
    if "wrong" not in said:
        print(machine.stdout[-6000:])
        sys.exit(f"{name}: no result, code {machine.returncode}")
    print(f"  {name}: " + ", ".join(f"{key} {value}" for key, value in said.items()))
    return {key: int(value) for key, value in said.items()}


def check(good, what):
    print(("good   " if good else "WRONG  ") + what)
    if not good:
        sys.exit(1)


def main():
    linux, device = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "virtio"
    size = int(sys.argv[3] if len(sys.argv) > 3 else 64) << 20
    WORK.mkdir(parents=True, exist_ok=True)
    make_box(linux)
    disk = WORK / "disk"
    own = ["own"] if device == "virtio" else []

    disk.write_bytes(hashlib.shake_256(b"six").digest(size))
    before = hashlib.sha256(disk.read_bytes()).hexdigest()
    expected = total(numbers_of(disk))
    for name in ["linux", *own]:
        said = run(name, 0, disk, device)
        check(said["sum"] == expected and said["pages"] == size // PAGE and said["wrong"] == 0, f"{name} reads every byte")
    check(hashlib.sha256(disk.read_bytes()).hexdigest() == before, "nobody changed the disk")

    for name, what in [("linux", 1), ("linux", 3)] + [(one, 1) for one in own]:
        with open(disk, "wb") as file:
            file.truncate(size)
        said = run(name, what, disk, device)
        ending = f" while {said['renewed']} containers end" if what == 3 else ""
        check(said["wrong"] == 0 and (what != 3 or said["renewed"] > 0), f"{name} writes and reads again{ending}")
        check(bool((numbers_of(disk) == wanted(size // PAGE)).all()), "every byte is in the file")
    disk.unlink()


main()
