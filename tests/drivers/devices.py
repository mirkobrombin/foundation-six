#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Tests drivers of Linux in a container with devices of a virtual machine, after build.sh and container/build.sh.

  devices.py LINUX DEVICE [MEGABYTES]

LINUX is the program that container/build.sh made, or `-` for only our own drivers. DEVICE is a disk, virtio or nvme (with our
own driver as well) or ahci, or a network card, virtio-net or e1000e. A card is on one wire with a card that our own driver has. Packets of all sizes go
both ways at once, and each byte is compared. With a disk each round starts a machine, and the bytes in the file of its
disk are compared with what the system read and wrote:
  read   a disk with random bytes, whose sum has to be the same inside and outside, also with our own driver
  write  the system fills the disk, and the file has to have every byte
  renew  the same, while containers are ended again and again
MORE has more arguments for QEMU, such as what it tells about a card.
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
CARDS = {
    "virtio-net": "virtio-net-pci,netdev=one,iommu_platform=on,disable-legacy=on",
    "e1000e": "e1000e,netdev=one",
}
DISKS = {
    "virtio": "virtio-blk-pci,drive=disk,iommu_platform=on,disable-legacy=on",
    "nvme": "nvme,drive=disk,serial=six",
    # The controller of this machine has only the older kind of interrupts.
    "ahci": "ide-hd,drive=disk,bus=ide.0",
}


# Our own drivers.
OWN = {"virtio": "disk", "nvme": "nvme"}


def total(numbers):
    """The sum that the program bulk tells: each page has a hash of its place and its numbers."""
    low, hashes = numpy.uint64(0xFFFFFFFF), numpy.arange(len(numbers), dtype=numpy.uint64)
    for column in range(numbers.shape[1]):
        for half in (numbers[:, column] & low, numbers[:, column] >> numpy.uint64(32)):
            hashes = (hashes ^ half) * numpy.uint64(0x9E3779B1) & low
            hashes ^= hashes >> numpy.uint64(15)
    return int(numpy.add.reduce(hashes))


def wanted(pages):
    """What the program bulk writes."""
    mixed = numpy.arange(1, pages * PAGE // 8 + 1, dtype=numpy.uint64) * numpy.uint64(0x9E3779B1)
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
    words = ["/linux", "seccomp=on", "mem=64M", "vfio_uml.device=0000:00:01.0", "panic=-1", "con0=fd:0,fd:1", "con=null",
        "loglevel=" + os.environ.get("LOG", "4")]
    (folder / "start").write_text("\n".join(words) + "\n")
    pack(folder, WORK / "box")


def start(name, what, *devices, driver=""):
    """Starts a system with these devices, and gives what it said."""
    services = WORK / "services"
    services.write_text((HERE / f"{name}.services").read_text().replace("WHAT", str(what)).replace("DRIVER", driver))
    bundle = WORK / "bundle.cpio"
    files = [str(WORK / "box")] if name != "own" else []
    subprocess.run([str(ROOT / "system/make.sh"), str(bundle), str(ROOT / "build/keys"), str(services), *files], check=True)
    # The firmware of the machine takes memory at the end of this file when it finds an NVMe disk.
    with open(bundle, "ab") as file:
        file.write(bytes(1 << 20))
    machine = subprocess.run(
        [str(ROOT / "run.sh"), *devices, *os.environ.get("MORE", "").split()],
        env={**os.environ, "BUNDLE": str(bundle), "MEMORY": "512", "LIMIT": os.environ.get("LIMIT", "200")},
        stdout=subprocess.PIPE, text=True, errors="replace")
    (WORK / "output").write_text(machine.stdout)
    return machine.stdout


def run(name, what, disk, device):
    """Lets the program bulk use the disk, and gives its numbers."""
    drive = f"file={disk},if=none,id=disk,format=raw,cache=unsafe"
    output = start(name, what, "-drive", drive, "-device", DISKS[device], driver=OWN.get(device, ""))
    said = dict(re.findall(r"bulk: (\w+) (\d+)", output))
    if "wrong" not in said:
        sys.exit(output[-6000:] + f"\n{name}: no result")
    print(f"  {name}: " + ", ".join(f"{key} {value}" for key, value in said.items()))
    return {key: int(value) for key, value in said.items()}


def check(good, what):
    print(("good   " if good else "WRONG  ") + what)
    if not good:
        sys.exit(1)


def test_card(device):
    # Our own driver counts only cards for virtual machines, and the container has the first one.
    output = start("wire", int(device == "virtio-net"), "-netdev", "hubport,id=one,hubid=0", "-device", CARDS[device], "-netdev",
        "hubport,id=two,hubid=0", "-device", CARDS["virtio-net"].replace("one", "two"))
    print(output[-1500:])
    check("all bytes right" in output, f"{device} sends and receives every byte")


def test_disk(device, size, names):
    disk = WORK / "disk"

    disk.write_bytes(hashlib.shake_256(b"six").digest(size))
    before = hashlib.sha256(disk.read_bytes()).hexdigest()
    expected = total(numbers_of(disk))
    for name in names:
        said = run(name, 0, disk, device)
        check(said["sum"] == expected and said["pages"] == size // PAGE and said["wrong"] == 0, f"{name} reads every byte")
    check(hashlib.sha256(disk.read_bytes()).hexdigest() == before, "nobody changed the disk")

    for name, what in [(name, 1) for name in names] + [("linux", 3)] * ("linux" in names):
        with open(disk, "wb") as file:
            file.truncate(size)
        said = run(name, what, disk, device)
        ending = f" while {said['renewed']} containers end" if what == 3 else ""
        check(said["wrong"] == 0 and (what != 3 or said["renewed"] > 0), f"{name} writes and reads again{ending}")
        check(bool((numbers_of(disk) == wanted(size // PAGE)).all()), "every byte is in the file")
    disk.unlink()


def main():
    linux, device = sys.argv[1:3]
    WORK.mkdir(parents=True, exist_ok=True)
    names = (["linux"] if linux != "-" else []) + (["own"] if device in OWN else [])
    if linux != "-":
        make_box(linux)
    if device in CARDS:
        test_card(device)
    else:
        test_disk(device, int(sys.argv[3] if len(sys.argv) > 3 else 64) << 20, names)


main()
